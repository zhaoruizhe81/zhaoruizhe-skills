// x86 Proteus VSM. Record accepted transient points, never Newton iterations.
#include <windows.h>
#include <share.h>
#include <cstdio>
#include <cstdlib>
#include <cmath>
#include <vector>
#include <algorithm>
#include <vsm.hpp>
static_assert(sizeof(void*)==4 && DSIMTICK==1e-12,"Win32 ps required");
namespace {
struct Point {double time, voltage;};
long long number(IINSTANCE* inst, const char* key) {
    const char* text=inst->getstrval(const_cast<char*>(key));
    return text ? _atoi64(text) : -1;
}
class Probe final : public ISPICEMODEL {
    SPICENODE node[4]={};
    FILE* log=nullptr;
    int count=0, source=-1;
    double *diagonal=nullptr, gain=0, stop=0, step=0;
    unsigned seq=0;
    std::vector<Point> points;
    void close(){if(log) fclose(log);log=nullptr;}
    double volts(double time) const {
        auto b=std::upper_bound(points.begin(),points.end(),time,
                 [](double t,const Point& p){return t<p.time;});
        if(b==points.begin()) return b->voltage;
        const Point& a=*(b-1);
        return b==points.end() ? a.voltage : a.voltage+(time-a.time)*(b->voltage-a.voltage)/(b->time-a.time);
    }
public:
    ~Probe(){close();}
    INT isanalog(CHAR*) override {return TRUE;}
    VOID setup(IINSTANCE* inst, ISPICECKT* c) override {
        int group=int(number(inst,"PRQGROUP"));
        count=int(number(inst,"PRQCOUNT")); source=int(number(inst,"PRQSOURCE"))-1;
        const long long ps=number(inst,"PRQSTOP"), dt=number(inst,"PRQSTEP");
        if(group<0||group>=16||count<1||count>4||source>=count||source< -1||ps<=0||dt<=0) return;
        stop=ps*1.e-12;step=dt*1.e-12;
        wchar_t dir[MAX_PATH]={}, path[MAX_PATH]={};
        DWORD n=GetEnvironmentVariableW(L"PRQ_ANALOG_DIR",dir,MAX_PATH);
        if(!n||n>MAX_PATH-24) return;
        swprintf_s(path,L"%s\\analog-%02d.in",dir,group);
        FILE* input=_wfsopen(path,L"rb",_SH_DENYWR);
        if(!input) return;
        char token[33]={}; double ohms=0;
        int fields=fscanf(input,"%32[0-9a-f] %lf",token,&ohms);
        long long at; double v;
        while(fscanf(input,"%lld %lf",&at,&v)==2 && points.size()<=4096) {
            if(at<0||at>ps||!std::isfinite(v)||fabs(v)>100||(!points.empty()&&at*1.e-12<=points.back().time)){fields=0;break;}
            points.push_back({at*1.e-12,v});
        }
        fclose(input);
        if(fields!=2||strlen(token)!=32||points.size()>4096) return;
        for(int i=0;i<count;i++) {char pin[]={char('A'+i),0};node[i]=inst->getspicenode(pin,TRUE);}
        // Only an explicitly enabled source contributes a Norton stamp.
        if(source>=0){
            if(points.empty()||points[0].time!=0||!(ohms>=0.001&&ohms<=1.e9)||!node[source])return;
            gain=1./ohms;
            diagonal=c->allocsmp(node[source],node[source]);
            if(!diagonal)return;
        }else if(!points.empty()||ohms!=0)return;
        swprintf_s(path,L"%s\\analog-%02d.raw",dir,group);
        log=_wfsopen(path,L"wbx",_SH_DENYWR);
        if(!log)return;
        setvbuf(log,nullptr,_IOFBF,32768);
        fprintf(log,"PRQA1 %s %d %d %lld %lld s V\n",token,group,count,ps,dt);
        fflush(log);
    }
    VOID runctrl(RUNMODES m) override {if(m==RM_STOP)close();}
    VOID actuate(REALTIME,ACTIVESTATE) override {}
    BOOL indicate(REALTIME,ACTIVEDATA*) override {return FALSE;}
    VOID dcload(REALTIME time,SPICEMODES,DOUBLE*,DOUBLE* rhs) override {
        if(diagonal){*diagonal+=gain;rhs[node[source]]+=gain*volts(time);}
    }
    VOID accept(REALTIME time,DOUBLE* rhs) override {
        if(!log)return;
        if(seq>=1000000){fputs("OVERFLOW\n",log);close();return;}
        fprintf(log,"%u %.17g",seq++,time);
        for(int i=0;i<count;i++)fprintf(log," %.17g",node[i]?rhs[node[i]]:0.);
        fputc('\n',log);
        if(!(seq%512))fflush(log);
        if(time>=stop-1.e-16){fprintf(log,"END %u\n",seq);close();}
    }
    VOID acload(SPICEFREQ,DOUBLE*,DOUBLE*) override {}
    VOID trunc(REALTIME time,REALTIME* dt) override {
        if(!log)return;
        // 8.17 has no transient breakpoint queue during setup().
        auto next=std::upper_bound(points.begin(),points.end(),time+1.e-16,
                    [](double t,const Point& p){return t<p.time;});
        double until=(next==points.end()?stop:next->time)-time;
        if(*dt>step)*dt=step;
        if(until>1.e-16 && *dt>until)*dt=until;
    }
};
class Fixture final : public IACTIVEMODEL {
public:
    VOID initialize(ICOMPONENT*) override {}
    ISPICEMODEL* getspicemodel(CHAR*) override {return new Probe();}
    IDSIMMODEL* getdsimmodel(CHAR*) override {return nullptr;}
    VOID plot(ACTIVESTATE) override {}
    VOID animate(INT,ACTIVEDATA*) override {}
    BOOL actuate(WORD,INT,INT,DWORD) override {return FALSE;}
};
}
extern "C" __declspec(dllexport) IACTIVEMODEL* createactivemodel(CHAR*,ILICENCESERVER*){return new Fixture();}
extern "C" __declspec(dllexport) VOID deleteactivemodel(IACTIVEMODEL* m){delete static_cast<Fixture*>(m);}
extern "C" __declspec(dllexport) ISPICEMODEL* createspicemodel(CHAR*,ILICENCESERVER*){return new Probe();}
extern "C" __declspec(dllexport) VOID deletespicemodel(ISPICEMODEL* m){delete static_cast<Probe*>(m);}
