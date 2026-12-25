/* Config macros and the Run array are generated from validated JSON. */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <math.h>
#include <opnet.h>
#include <ema.h>
#include <opnet_emadefs.h>
#include <prg_list_funcs.h>
#include <prg_mem_funcs.h>

typedef EmaT_Model_Id Model;
typedef EmaT_Object_Id Obj;
typedef struct { char *name, *net; int interval, seed; double duration; } Run;
#include "config.h"
#define LEN(a) (sizeof(a)/sizeof(*a))
#define SET(m,o,k,v) Ema_Object_Attr_Set(m,o,k,COMP_CONTENTS,v,EMAC_EOL)
#define GET(m,o,k,v) Ema_Object_Attr_Get(m,o,k,COMP_CONTENTS,v,EMAC_EOL)
#define REQUIRE(c,s) do { if (!(c)) { fprintf(stderr,"OPQ ERROR line %d: %s\n",__LINE__,s); exit(1); } } while(0)
#define FORMAT PREFIX "_format"
#define LINK PREFIX "_link"
#define HUB PREFIX "_hub"
#define NODE PREFIX "_node"
#define HUBPROC HUB "_proc"
#define NODEPROC NODE "_proc"

static Model load(int type, const char *name) {
    Model m = Ema_Model_Read(type,name);
    REQUIRE(m != EMAC_NULL_MOD_ID,name);
    return m;
}
static void save(Model m, const char *name) {
    REQUIRE(Ema_Model_Write(m,name)==EMAC_SUCCESS,name);
    Ema_Model_Destroy(m);
}
static int count(Model m, int type) {
    int n=-1;
    Ema_Model_Attr_Get(m,ATTR_EMA_NUM_OBJECTS,COMP_OBTYPE(type),&n,EMAC_EOL);
    REQUIRE(n>=0,"object count");
    return n;
}
static Obj named(Model m, int type, const char *name) {
    int i,n=count(m,type);
    Obj match=EMAC_NULL_OBJ_ID;
    for(i=0;i<n;i++) {
        Obj o=Ema_Object_Nth(m,type,i);
        char buf[EMAC_STR_LEN]={0};
        GET(m,o,"name",buf);
        if(!strcmp(name,buf)) {
            REQUIRE(match==EMAC_NULL_OBJ_ID,name);
            match=o;
        }
    }
    if(match==EMAC_NULL_OBJ_ID) for(i=0;i<n;i++) {
        char buf[EMAC_STR_LEN]={0};
        GET(m,Ema_Object_Nth(m,type,i),"name",buf);
        printf("OPQ available %d %d %s\n",type,i,buf);
    }
    REQUIRE(match!=EMAC_NULL_OBJ_ID,name);
    return match;
}
static void string_attr(Model m,Obj o,char *key,const char *expected,int check) {
    char buf[EMAC_STR_LEN]={0};
    if(!check) {
        SET(m,o,key,expected);
        if(!strcmp(key,"model")) Ema_Object_Attr_Set(m,o,key,COMP_INTENDED,EMAC_DISABLED,
            key,COMP_USER_INTENDED,EMAC_ENABLED,EMAC_EOL);
        return;
    }
    GET(m,o,key,buf);
    if(strcmp(buf,expected)) fprintf(stderr,"%s: got '%s', expected '%s'\n",key,buf,expected);
    REQUIRE(!strcmp(buf,expected),key);
}
static int number(Model m,Obj o,char *key) {
    int n=-1;
    GET(m,o,key,&n);
    return n;
}
static Obj channel(Model m,Obj o) {
    Obj container=number(m,o,"channel"), data=EMAC_NULL_OBJ_ID;
    Ema_Object_Attr_Get(m,container,"list",COMP_ARRAY_CONTENTS(0),&data,EMAC_EOL);
    REQUIRE(data!=EMAC_NULL_OBJ_ID,"empty channel");
    return data;
}
static Obj pos(Model m,int type,double x,double y) {
    Obj p=Ema_Object_Create(m,type);
    SET(m,p,"x",x); SET(m,p,"y",y);
    return p;
}
static void wire(Model m,int i,Obj src,int a,Obj dst,int b,int check) {
    char name[32];
    Obj s;
    sprintf(name,"strm_%d",i);
    if(!check) {
        s=Ema_Object_Create(m,OBJ_ND_STRM);
        SET(m,s,"name",name);
    } else s=named(m,OBJ_ND_STRM,name);
    if(check) {
        REQUIRE(number(m,s,"src module")==src && number(m,s,"dest module")==dst &&
                number(m,s,"src stream")==a && number(m,s,"dest stream")==b,name);
    } else {
        SET(m,s,"src module",src); SET(m,s,"dest module",dst);
        SET(m,s,"src stream",a); SET(m,s,"dest stream",b);
    }
}
/* Build a fresh model. Resizing a loaded 14.5 node can serialize stale IDs. */
static Obj transceiver(Model m,int type,char *name,int create) {
    if(create) {
        int tx=type==OBJ_ND_PT_TX;
        Obj mod=Ema_Object_Create(m,type);
        Obj c=Ema_Object_Create(m,OBJ_ATTR_COMP_VALUE);
        Obj ch=Ema_Object_Create(m,tx?OBJ_ND_PT_TXCH:OBJ_ND_PT_RXCH);
        SET(m,mod,"name",name);
        SET(m,mod,"icon name",tx?"pt_tx":"pt_rx");
        SET(m,mod,"doc file",tx?"nd_ptp_transmitter":"nd_ptp_receiver");
        SET(m,ch,"data rate",9600.);
        SET(m,c,"count",1);
        Ema_Object_Attr_Set(m,c,"list",COMP_ARRAY_CONTENTS(0),ch,EMAC_EOL);
        SET(m,mod,"channel",c);
        return mod;
    }
    return named(m,type,name);
}
static void attribute(Model m,Obj o,char *key,char *value,int promote) {
    Obj props=Ema_Object_Create(m,OBJ_ATTR_PROPS);
    Ema_Object_Attr_Set(m,props,"units",COMP_CONTENTS,"",
        "default value",COMP_CONTENTS_TYPE,EMAC_STRING,"default value",COMP_CONTENTS,value,
        "comments",COMP_CONTENTS,prg_list_create(),"data type",COMP_CONTENTS,EMAC_STRING,
        "symbol map list",COMP_INTENDED,EMAC_DISABLED,"count properties",COMP_INTENDED,EMAC_DISABLED,
        "list attribute definitions",COMP_INTENDED,EMAC_DISABLED,EMAC_EOL);
    Ema_Object_Prom_Attr_Set(m,o,key,props);
    Ema_Object_Attr_Set(m,o,key,COMP_CONTENTS,value,key,COMP_PROMOTE,promote,EMAC_EOL);
}
static void node_model(int hub,int check) {
    int i,n=hub?NODES:1;
    const char *name=hub?HUB:NODE;
    Model m=check?load(MOD_NODE,name):Ema_Model_Create(MOD_NODE);
    Obj proc;
    if(!check) {
        Ema_Model_Attr_Set(m,"fixed icon",COMP_CONTENTS,hub?"fixed_node":"fixed_comm",EMAC_EOL);
        proc=Ema_Object_Create(m,OBJ_ND_PROCESSOR);
        SET(m,proc,"name",hub?"hub":"proc");
        SET(m,proc,"position",pos(m,OBJ_ND_POS,310.,60.+40.*(n-1)));
        if(!hub) Ema_Object_Attr_Set(m,proc,"begsim intrpt",COMP_TOGGLE,EMAC_ENABLED,EMAC_EOL);
    } else proc=named(m,OBJ_ND_PROCESSOR,hub?"hub":"proc");
    string_attr(m,proc,"process model",hub?HUBPROC:NODEPROC,check);
    if(PROMOTED && !hub) {
        Obj src=check?named(m,OBJ_ND_PROCESSOR,"src"):Ema_Object_Create(m,OBJ_ND_PROCESSOR);
        if(!check) {
            char interval[64];
            SET(m,src,"name","src"); SET(m,src,"position",pos(m,OBJ_ND_POS,310.,190.));
            SET(m,src,"process model","simple_source");
            attribute(m,src,"Packet Format",FORMAT,0);
            attribute(m,src,"Packet Size","constant (" BITS ")",0);
            sprintf(interval,"constant (%d)",runs[0].interval);
            attribute(m,src,"Packet Interarrival Time",interval,1);
        } else {
            int promoted=-1;
            string_attr(m,src,"process model","simple_source",1);
            Ema_Object_Attr_Get(m,src,"Packet Interarrival Time",COMP_PROMOTE,&promoted,EMAC_EOL);
            REQUIRE(promoted==1,"src.Packet Interarrival Time is not promoted");
            string_attr(m,src,"Packet Format",FORMAT,1);
            string_attr(m,src,"Packet Size","constant (" BITS ")",1);
        }
        wire(m,2,src,0,proc,1,check);
    }
    if(check) {
        REQUIRE(count(m,OBJ_ND_PT_RX)==n && count(m,OBJ_ND_PT_TX)==n,name);
        REQUIRE(count(m,OBJ_ND_STRM)==2*n+(PROMOTED && !hub),"packet stream count");
    }
    for(i=0;i<n;i++) {
        Obj rx,tx;
        char a[32]="rcv",b[32]="xmt";
        if(hub) { sprintf(a,"rcv%d",i); sprintf(b,"xmt%d",i); }
        rx=transceiver(m,OBJ_ND_PT_RX,a,!check);
        tx=transceiver(m,OBJ_ND_PT_TX,b,!check);
        if(!check) {
            SET(m,rx,"position",pos(m,OBJ_ND_POS,80.,60.+i*80.));
            SET(m,tx,"position",pos(m,OBJ_ND_POS,540.,60.+i*80.));
        }
        string_attr(m,channel(m,rx),"packet formats",FORMAT,check);
        string_attr(m,channel(m,tx),"packet formats",FORMAT,check);
        if(check) {
            double rxrate=0.,txrate=0.;
            GET(m,channel(m,rx),"data rate",&rxrate);
            GET(m,channel(m,tx),"data rate",&txrate);
            REQUIRE(rxrate==9600. && txrate==9600.,"channel data rate");
        }
        wire(m,2*i,rx,0,proc,i,check);
        wire(m,2*i+1,proc,i,tx,0,check);
        if(check) printf("OPQ wiring %s -> %s[%d] -> %s\n",a,name,i,b);
    }
    if(check) Ema_Model_Destroy(m); else save(m,name);
}
static PrgT_List *text(const char **lines,int n) {
    PrgT_List *list=prg_list_create();
    int i;
    /* Keep text elements on the same allocator as the EMA list. */
    for(i=0;i<n;i++) {
        size_t length=strlen(lines[i])+1;
        char *line=prg_mem_alloc(length);
        REQUIRE(line,"process text allocation");
        memcpy(line,lines[i],length);
        prg_list_insert(list,(VosT_Address)line,i);
    }
    return list;
}
static void processes(void) {
    const char *header[]={"#define SRC_ARRVL (op_intrpt_type()==OPC_INTRPT_SELF)",
        "#define RCV_ARRVL (op_intrpt_type()==OPC_INTRPT_STRM && op_intrpt_strm()==0)"};
    const char *init[]={"address_dist=op_dist_load(\"uniform_int\",0," MAX_ADDRESS ");",
        "ete_gsh=op_stat_reg(\"ETE Delay\",OPC_STAT_INDEX_NONE,OPC_STAT_GLOBAL);","schedule_packet();"};
    const char *body[]={"static void schedule_packet(void)","{","int interval;",
        "Objid subnet=op_topo_parent(op_topo_parent(op_id_self()));",
        "op_ima_obj_attr_get_int32(subnet,\"user id\",&interval);",
        "op_intrpt_schedule_self(op_sim_time()+interval,0);","}",
        "static void xmt(void)","{","Packet *pk;","FIN(xmt());",
        "pk=op_pk_create_fmt(\"" FORMAT "\");",
        "op_pk_nfd_set_int32(pk,\"dest_address\",(int)op_dist_outcome(address_dist));",
        "op_pk_total_size_set(pk," BITS ");","op_pk_send(pk,0);","schedule_packet();","FOUT;","}",
        "static void rcv(void)","{","Packet *pk;","FIN(rcv());","pk=op_pk_get(0);",
        "op_stat_write(ete_gsh,op_sim_time()-op_pk_creation_time_get(pk));","op_pk_destroy(pk);","FOUT;","}"};
    Model m=load(MOD_PROCESS,"pksw2_nd_proc_ref");
    Obj state=named(m,OBJ_PR_STATE,"init");
    puts("OPQ process loaded template");
    if(PROMOTED) {
        int i;
        header[0]="#define SRC_ARRVL (op_intrpt_type()==OPC_INTRPT_STRM && op_intrpt_strm()==1)";
        init[2]="";
        for(i=0;i<LEN(body);i++) {
            if(strstr(body[i],"pk=op_pk_create_fmt")) body[i]="pk=op_pk_get(1);";
            if(!strcmp(body[i],"schedule_packet();")) body[i]="";
        }
    }
    Ema_Model_Attr_Set(m,"header block",COMP_CONTENTS,text(header,LEN(header)),
        "function block",COMP_CONTENTS,text(body,LEN(body)),EMAC_EOL);
    SET(m,state,"Enter Execs",text(init,LEN(init)));
    puts("OPQ process saving " NODEPROC);
    save(m,NODEPROC);
}
static void models(int check) {
    Model m=load(MOD_PK_FORMAT,check?FORMAT:"pksw_format_ref");
    Obj field=named(m,OBJ_PF_FIELD,"dest_address"),assignment;
    REQUIRE(number(m,field,"size")==32,"address size");
    if(check) Ema_Model_Destroy(m); else save(m,FORMAT);
    m=load(MOD_LINK,check?LINK:"pksw_link_ref");
    assignment=named(m,OBJ_LNK_ATTR_ASSGN,"packet formats");
    if(!check) Ema_Object_Attr_Set(m,assignment,"value",COMP_CONTENTS_TYPE,EMAC_STRING,EMAC_EOL);
    string_attr(m,assignment,"value",FORMAT,check);
    if(check) Ema_Model_Destroy(m); else save(m,LINK);
    if(!check) save(load(MOD_PROCESS,"pksw_hub_proc_ref"),HUBPROC);
    else { Ema_Model_Destroy(load(MOD_PROCESS,NODEPROC)); Ema_Model_Destroy(load(MOD_PROCESS,HUBPROC)); }
    node_model(0,check); node_model(1,check);
}
static void project(int check) {
    Model m;
    int i;
    m=check?load(MOD_PROJECT,PROJECT):Ema_Model_Create(MOD_PROJECT);
    if(check) REQUIRE(count(m,OBJ_PJ_SCENARIO)==LEN(runs),PROJECT);
    for(i=0;i<LEN(runs);i++) {
        Obj sc;
        if(check) {
            Obj saved=EMAC_NULL_OBJ_ID;
            sc=named(m,OBJ_PJ_SCENARIO,runs[i].name);
            Ema_Model_Attr_Get(m,"scenario",COMP_ARRAY_CONTENTS(i),&saved,EMAC_EOL);
            REQUIRE(saved==sc,"project scenario order");
            continue;
        }
        sc=Ema_Object_Create(m,OBJ_PJ_SCENARIO);
        SET(m,sc,"name",runs[i].name);
        Ema_Model_Attr_Set(m,"scenario",COMP_ARRAY_CONTENTS(i),sc,EMAC_EOL);
    }
    if(check) Ema_Model_Destroy(m);
    else {
        Ema_Model_Attr_Set(m,"current scenario",COMP_CONTENTS,0,EMAC_EOL);
        save(m,PROJECT);
    }
}
static void sequences(int check) {
    Model m;
    int i,j;
    for(i=0;i<LEN(runs);i++) {
        Run r=runs[i];
        Obj seq;
        char vector[128];
        double duration=0;
        m=load(MOD_PROBES,check?r.net:"pksw2_net_ref-baseline");
        if(!check) Ema_Model_Attr_Set(m,"network name",COMP_CONTENTS,r.net,EMAC_EOL);
        else {
            char network_name[EMAC_STR_LEN]={0};
            Ema_Model_Attr_Get(m,"network name",COMP_CONTENTS,network_name,EMAC_EOL);
            REQUIRE(!strcmp(network_name,r.net),"probe network");
            REQUIRE(count(m,OBJ_PB_GSPROBE)==1,"global probe count");
            string_attr(m,Ema_Object_Nth(m,OBJ_PB_GSPROBE,0),"statistic","ETE Delay",1);
        }
        REQUIRE(count(m,OBJ_PB_LKPROBE)==2,"link probes");
        for(j=0;j<2;j++) {
            Obj o=Ema_Object_Nth(m,OBJ_PB_LKPROBE,j);
            string_attr(m,o,"subnet","top.pksw2",check);
            string_attr(m,o,"link",PROBE_LINK,check);
            string_attr(m,o,"statistic",j?"utilization <--":"utilization -->",check);
        }
        if(check) Ema_Model_Destroy(m); else save(m,r.net);
        m=check?load(MOD_SIM_SEQ,r.net):Ema_Model_Create(MOD_SIM_SEQ);
        seq=check?named(m,OBJ_SEQ_RUN,r.name):Ema_Object_Create(m,OBJ_SEQ_RUN);
        sprintf(vector,"%s-DES-1",r.net);
        string_attr(m,seq,"network",r.net,check);
        string_attr(m,seq,"probe file",r.net,check);
        string_attr(m,seq,"vector file",vector,check);
        if(PROMOTED) {
            char value[64];
            Obj arg=check?named(m,OBJ_SEQ_ARG,"*.*.src.Packet Interarrival Time"):Ema_Object_Create(m,OBJ_SEQ_ARG);
            sprintf(value,"constant (%d)",r.interval);
            if(!check) {
                SET(m,arg,"name","*.*.src.Packet Interarrival Time");
                Ema_Object_Attr_Set(m,seq,"argument list",COMP_ARRAY_CONTENTS(0),arg,EMAC_EOL);
            }
            string_attr(m,arg,"value",value,check);
            if(check) {
                Obj saved=EMAC_NULL_OBJ_ID;
                Ema_Object_Attr_Get(m,seq,"argument list",COMP_ARRAY_CONTENTS(0),&saved,EMAC_EOL);
                REQUIRE(saved==arg,"sequence argument is not linked to the run");
            }
        }
        if(check) {
            GET(m,seq,"duration",&duration);
            REQUIRE(duration==r.duration && number(m,seq,"seed")==r.seed,r.net);
            Ema_Model_Destroy(m);
        } else {
            SET(m,seq,"name",r.name); SET(m,seq,"seed",r.seed);
            SET(m,seq,"duration",r.duration);
            Ema_Object_Attr_Set(m,seq,"noprompt",COMP_TOGGLE,EMAC_ENABLED,EMAC_EOL);
            SET(m,seq,"pos",pos(m,OBJ_SEQ_POS,50.,50.));
            save(m,r.net);
        }
    }
}
static void subnet(Model m,Obj s,Obj view,Obj parent,char *name) {
    int top=parent==EMAC_NULL_OBJ_ID;
    SET(m,view,"min x",-20.); SET(m,view,"min y",-20.);
    SET(m,view,"grid step",1.5); SET(m,view,"resolution",25.034);
    SET(m,view,"grid style",2); SET(m,view,"grid color",21);
    SET(m,s,"name",name); SET(m,s,"subnet",parent);
    SET(m,s,"x position",top?0.:-28.4); SET(m,s,"y position",top?0.:14.);
    SET(m,s,"x span",top?360.:29.16); SET(m,s,"y span",top?180.:18.56);
    SET(m,s,"icon name","subnet"); SET(m,s,"grid unit",5);
    SET(m,s,"iso-elev-map list",prg_list_create()); SET(m,s,"view","Default View");
    Ema_Object_Attr_Set(m,s,"view stack",COMP_ARRAY_CONTENTS(0),view,EMAC_EOL);
}
static void locate(Model m,Obj node,Obj sub,char *name,double x,double y) {
    SET(m,node,"name",name); SET(m,node,"subnet",sub);
    SET(m,node,"x position",x); SET(m,node,"y position",y);
}
static void network(Run r,int check) {
    Model m=check?load(MOD_NETWORK,r.net):Ema_Model_Create(MOD_NETWORK);
    Obj sub,hub,nodes[NODES];
    int i,j;
    double x[NODES],y[NODES];
    char name[64];
    if(!check) {
        Obj top=Ema_Object_Create(m,OBJ_NT_SUBNET_FIX);
        Obj tv=Ema_Object_Create(m,OBJ_NT_SUBNET_VIEW);
        sub=Ema_Object_Create(m,OBJ_NT_SUBNET_FIX);
        subnet(m,top,tv,EMAC_NULL_OBJ_ID,"top");
        subnet(m,sub,Ema_Object_Create(m,OBJ_NT_SUBNET_VIEW),top,"pksw2");
        if(!PROMOTED) SET(m,sub,"user id",r.interval);
        Ema_Model_Attr_Set(m,"view subnet",COMP_CONTENTS,top,"ext fileset",COMP_CONTENTS,prg_list_create(),
            "keywords list",COMP_CONTENTS,prg_list_create(),"view index list",COMP_CONTENTS,prg_list_create(),EMAC_EOL);
        hub=Ema_Object_Create(m,OBJ_NT_NODE_FIXED);
        locate(m,hub,sub,"hub",0.,0.);
    } else {
        sub=named(m,OBJ_NT_SUBNET_FIX,"pksw2");
        if(!PROMOTED) REQUIRE(number(m,sub,"user id")==r.interval,r.net);
        REQUIRE(count(m,OBJ_NT_NODE_FIXED)==NODES+1 && count(m,OBJ_NT_PTDUP_LINK)==NODES,r.net);
        hub=named(m,OBJ_NT_NODE_FIXED,"hub");
    }
    string_attr(m,hub,"model",HUB,check);
    if(check) REQUIRE(number(m,hub,"subnet")==sub,"hub subnet");
    for(i=0;i<NODES;i++) {
        double theta=6.283185307179586*i/NODES;
        x[i]=12.*cos(theta); y[i]=12.*sin(theta);
        sprintf(name,"node_%d",i);
        nodes[i]=check?named(m,OBJ_NT_NODE_FIXED,name):Ema_Object_Create(m,OBJ_NT_NODE_FIXED);
        if(!check) locate(m,nodes[i],sub,name,x[i],y[i]);
        string_attr(m,nodes[i],"model",NODE,check);
        if(check) REQUIRE(number(m,nodes[i],"subnet")==sub,"terminal subnet");
    }
    for(i=0;i<NODES;i++) {
        Obj link;
        char *keys[]={"transmitter a","receiver a","transmitter b","receiver b"};
        char *formats[]={"node_%d.xmt","node_%d.rcv","hub.xmt%d","hub.rcv%d"};
        sprintf(name,"node_%d <-> hub",i);
        link=check?named(m,OBJ_NT_PTDUP_LINK,name):Ema_Object_Create(m,OBJ_NT_PTDUP_LINK);
        if(!check) SET(m,link,"name",name);
        string_attr(m,link,"model",LINK,check);
        for(j=0;j<4;j++) {
            sprintf(name,formats[j],i);
            string_attr(m,link,keys[j],name,check);
            if(!check) Ema_Object_Attr_Set(m,link,keys[j],COMP_INTENDED,EMAC_DISABLED,
                keys[j],COMP_USER_INTENDED,EMAC_ENABLED,EMAC_EOL);
        }
        if(check) {
            double rate=0.;
            GET(m,link,"data rate",&rate);
            REQUIRE(rate==9600.,"link data rate");
            REQUIRE(number(m,link,"site a")==nodes[i] && number(m,link,"site b")==hub,name);
            REQUIRE(number(m,link,"subnet")==sub,"link subnet");
            string_attr(m,link,"packet formats",FORMAT,1);
            continue;
        }
        SET(m,link,"data rate",9600.); SET(m,link,"packet formats",FORMAT);
        SET(m,link,"error model","error_zero_err"); SET(m,link,"ecc model","ecc_zero_err");
        SET(m,link,"site a",nodes[i]); SET(m,link,"site b",hub); SET(m,link,"subnet",sub);
        SET(m,link,"line style","solid"); SET(m,link,"thickness",1);
        SET(m,link,"arrowheads","head and tail"); SET(m,link,"symbol","none");
        Ema_Object_Attr_Set(m,link,"path",COMP_ARRAY_CONTENTS(0),pos(m,OBJ_NT_POS,x[i],y[i]),
            "path",COMP_ARRAY_CONTENTS(1),pos(m,OBJ_NT_POS,0.,0.),EMAC_EOL);
    }
    if(check) {
        printf("OPQ network %s nodes=%d interval=%d seed=%d duration=%g\n",r.net,NODES,r.interval,r.seed,r.duration);
        Ema_Model_Destroy(m);
    } else {
        save(m,r.net);
        m=load(MOD_NETWORK,r.net);
        save(m,r.net);
    }
}
#include "snapshot.h"
#include "catalog.h"
#ifdef GRAPH_V2
#include "graph.h"
#endif
int main(int argc,char **argv) {
    int i;
    char *mode;
    setvbuf(stdout,NULL,_IONBF,0);
    Ema_Init(EMAC_MODE_ERR_PRINT,argc,argv);
    mode=getenv("OPQ_MODE");
    REQUIRE(mode,"mode");
    if(!strcmp(mode,"catalog")) catalog();
#ifdef GRAPH_V2
    else if(!strncmp(mode,"graph_",6)) graph(mode+6);
#endif
    else if(!strcmp(mode,"doctor")) {
        Ema_Model_Destroy(load(MOD_PK_FORMAT,"pksw_format_ref"));
        Ema_Model_Destroy(load(MOD_LINK,"pksw_link_ref"));
        Ema_Model_Destroy(load(MOD_PROCESS,"pksw_hub_proc_ref"));
        Ema_Model_Destroy(load(MOD_PROCESS,"pksw2_nd_proc_ref"));
        Ema_Model_Destroy(load(MOD_PROBES,"pksw2_net_ref-baseline"));
    }
    else if(!strcmp(mode,"process")) processes();
    else if(!strcmp(mode,"build")) models(0);
    else if(!strcmp(mode,"project")) project(0);
    else if(!strcmp(mode,"sequences")) sequences(0);
    else if(!strcmp(mode,"net")) {
        Model hub=load(MOD_NODE,HUB),node=load(MOD_NODE,NODE),link=load(MOD_LINK,LINK);
        for(i=0;i<LEN(runs);i++) network(runs[i],0);
        Ema_Model_Destroy(hub); Ema_Model_Destroy(node); Ema_Model_Destroy(link);
    }
    else if(!strcmp(mode,"snapshot")) snapshot();
    else if(!strcmp(mode,"inspect")) {
        models(1); project(1); sequences(1);
        for(i=0;i<LEN(runs);i++) network(runs[i],1);
    } else return 1;
    printf("OPQ OK %s\n",mode);
    return 0;
}
