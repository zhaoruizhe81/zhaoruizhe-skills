// Proteus 8.17 x86. One coordinator per project process. Digital group 0
// hands the controller a complete prefix ending one ps before its callback.
#include <windows.h>
#include <share.h>
#include <cstdio>
#include <cstdlib>
#include <vector>
#include <vsm.hpp>
static_assert(sizeof(void*)==4 && DSIMTICK==1e-12, "Win32 ps required");

namespace {
struct Edge { ABSTIME at; int pin, level; };
struct Frame { ABSTIME at; int group, mode, state[4]; };
std::vector<Frame> pending;
bool overflow;
IDSIMPIN* outputs[64];
double volts[16], observed[16];
bool active[16], wired[16];
int number(IINSTANCE* inst, CHAR* key) {
    const char* text=inst->getstrval(key);
    return text ? atoi(text) : -1;
}

// A voltage stimulus with 1 ohm output impedance on the wiper network.
// It remains disconnected until explicitly requested, leaving the pot intact.
class Analog final : public ISPICEMODEL {
    int index=-1;
    SPICENODE node;
    double* diagonal=nullptr;
public:
    INT isanalog(CHAR*) override { return TRUE; }
    VOID setup(IINSTANCE* inst, ISPICECKT* c) override {
        char key[]="PRQGROUP", a[]="A";
        index=number(inst,key)-200;
        if(index<0 || index>=16) return;
        node=inst->getspicenode(a,TRUE);
        diagonal=c->allocsmp(node,node);
        wired[index]=true; active[index]=false; observed[index]=0;
    }
    VOID runctrl(RUNMODES mode) override { if(mode==RM_STOP && diagonal) wired[index]=false; }
    VOID actuate(REALTIME,ACTIVESTATE) override {}
    BOOL indicate(REALTIME,ACTIVEDATA*) override { return FALSE; }
    VOID dcload(REALTIME,SPICEMODES,DOUBLE*,DOUBLE* rhs) override {
        if(diagonal && active[index]) { *diagonal+=1.; rhs[node]+=volts[index]; }
    }
    VOID accept(REALTIME,DOUBLE* rhs) override { if(diagonal) observed[index]=rhs[node]; }
    VOID acload(SPICEFREQ,DOUBLE*,DOUBLE*) override {}
    VOID trunc(REALTIME,REALTIME*) override {}
};

class Digital final : public IDSIMMODEL {
    int id=-1;
    IDSIMPIN* pin[4]={};
    IDSIMCKT* clock=nullptr;
    ABSTIME period=0;
    FILE* log=nullptr;
    wchar_t reply[MAX_PATH]={};
    std::vector<Edge> queue;
    size_t head=0;
    void close() { if(log) fclose(log); log=nullptr; }
    void schedule() {
        if(head<queue.size()) clock->setcallback(queue[head].at,this,2);
    }
    void exchange(ABSTIME t) {
        for(auto& f:pending) fprintf(log,"D %lld %d %d %d %d %d %d\n",f.at,f.group,f.mode,
                                    f.state[0],f.state[1],f.state[2],f.state[3]);
        pending.clear();
        for(int i=0;i<16;++i) if(wired[i]) fprintf(log,"V %d %.9g\n",i,observed[i]);
        if(overflow) { fprintf(log,"OVERFLOW\n"); close(); return; }
        fprintf(log,"T %lld\n",t-1); fflush(log);
        FILE* f=nullptr;
        const auto start=GetTickCount64();
        while(_wfopen_s(&f,reply,L"rb")) {
            if(GetTickCount64()-start>30000) { close(); return; }
            Sleep(1);
        }
        ABSTIME at;
        int count;
        bool ok=fscanf_s(f,"%lld%d",&at,&count)==2 && at==t-1 && count>=-1 && count<=65536;
        bool idle=head==queue.size();
        if(idle) {queue.clear();head=0;}
        for(int i=0;ok && i<count;++i) {
            Edge e;
            ok=fscanf_s(f,"%lld%d%d",&e.at,&e.pin,&e.level)==3 && e.at>t && e.pin>=0 && e.pin<80;
            if(!ok) break;
            if(e.pin>=64) {
                int n=e.pin-64;
                ok=wired[n] && e.level>=0 && e.level<=12000 && e.at==t+1;
                if(ok) { volts[n]=e.level/1000.; active[n]=true; }
            } else {
                ok=outputs[e.pin] && e.level>=0 && e.level<=2 && (queue.empty() || e.at>=queue.back().at);
                if(ok) queue.push_back(e);
            }
        }
        fclose(f); DeleteFileW(reply);
        if(!ok || count==-1) { fprintf(log,ok?"END %lld\n":"ERROR %lld\n",t-1); close(); return; }
        if(idle) schedule();
        clock->setcallback(t+period,this,1);
    }
public:
    ~Digital(){close();}
    INT isdigital(CHAR*) override { return TRUE; }
    VOID actuate(REALTIME,ACTIVESTATE) override {}
    BOOL indicate(REALTIME,ACTIVEDATA*) override { return FALSE; }
    VOID runctrl(RUNMODES mode) override { if(mode==RM_STOP) close(); }
    VOID setup(IINSTANCE* inst, IDSIMCKT* circuit) override {
        char key[]="PRQGROUP", tick[]="PRQTICK", tx[]="TXD", rts[]="RTS";
        id=number(inst,key);
        if(id>=100 && id<132) {
            outputs[(id-100)*2]=inst->getdsimpin(tx,TRUE);
            outputs[(id-100)*2+1]=inst->getdsimpin(rts,TRUE);
            return;
        }
        if(id<0 || id>=64) return;
        for(int i=0;i<4;i++){char p[]={char('A'+i),0};pin[i]=inst->getdsimpin(p,TRUE);}
        if(id) return;
        pending.clear(); overflow=false; queue.clear(); head=0;
        clock=circuit; period=number(inst,tick)*1000000000LL;
        wchar_t dir[MAX_PATH],path[MAX_PATH];
        DWORD n=GetEnvironmentVariableW(L"PRQ_RUN_DIR",dir,MAX_PATH);
        if(!n || n>MAX_PATH-20 || period<=0) return;
        swprintf_s(path,L"%s\\stream.raw",dir); swprintf_s(reply,L"%s\\reply.txt",dir);
        log=_wfsopen(path,L"wbx",_SH_DENYWR);
        if(!log) return;
        clock->setcallback(1,this,1);
    }
    VOID simulate(ABSTIME t,DSIMMODES m) override {
        if(id<0 || id>=64 || m==DSIMEND || !pin[0] || !pin[1] || !pin[2] || !pin[3]) return;
        if(pending.size()>=1000000){overflow=true;return;}
        pending.push_back({t,id,int(m),{int(pin[0]->istate()),int(pin[1]->istate()),
            int(pin[2]->istate()),int(pin[3]->istate())}});
    }
    VOID callback(ABSTIME t,EVENTID ev) override {
        if(ev==1 && log) exchange(t);
        if(ev==2 && log) {
            while(head<queue.size() && queue[head].at==t){
                Edge e=queue[head++]; outputs[e.pin]->setstate(t,0,e.level==2?FLT:e.level?SHI:SLO);
                fprintf(log,"I %lld %d %d\n",t,e.pin,e.level);
            }
            schedule();
        }
    }
};
class Fixture final : public IACTIVEMODEL {
    bool analog=false;
public:
    VOID initialize(ICOMPONENT* component) override {
        char group[]="PRQGROUP";
        const char* value=component->getprop(group);
        analog=value && atoi(value)>=200;
    }
    ISPICEMODEL* getspicemodel(CHAR*) override { return analog ? new Analog() : nullptr; }
    IDSIMMODEL* getdsimmodel(CHAR*) override { return analog ? nullptr : new Digital(); }
    VOID plot(ACTIVESTATE) override {}
    VOID animate(INT,ACTIVEDATA*) override {}
    BOOL actuate(WORD,INT,INT,DWORD) override { return FALSE; }
};
}
extern "C" __declspec(dllexport) IACTIVEMODEL* createactivemodel(CHAR*,ILICENCESERVER*) {return new Fixture();}
extern "C" __declspec(dllexport) VOID deleteactivemodel(IACTIVEMODEL* m){delete static_cast<Fixture*>(m);}
extern "C" __declspec(dllexport) IDSIMMODEL* createdsimmodel(CHAR*,ILICENCESERVER*){return new Digital();}
extern "C" __declspec(dllexport) VOID deletedsimmodel(IDSIMMODEL* m){delete static_cast<Digital*>(m);}
extern "C" __declspec(dllexport) ISPICEMODEL* createspicemodel(CHAR*,ILICENCESERVER*){return new Analog();}
extern "C" __declspec(dllexport) VOID deletespicemodel(ISPICEMODEL* m){delete static_cast<Analog*>(m);}
