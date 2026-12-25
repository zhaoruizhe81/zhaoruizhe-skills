/* Read the saved objects independently of the writer's expected wiring. */
static FILE *out;
static void quoted(const char *s) {
    const unsigned char *p=(const unsigned char *)s;
    fputc('"',out);
    for(;*p;p++) {
        if(*p<32) fprintf(out,"\\u%04x",*p);
        else {
            if(*p=='"' || *p=='\\') fputc('\\',out);
            fputc(*p,out);
        }
    }
    fputc('"',out);
}
static void string_value(Model m,Obj o,char *key) {
    char buf[EMAC_STR_LEN]={0};
    if(o==EMAC_NULL_OBJ_ID) { fputs("null",out); return; }
    GET(m,o,key,buf); quoted(buf);
}
static void prop(Model m,Obj o,char *key) {
    fprintf(out,",\"%s\":",key); string_value(m,o,key);
}
static void refname(Model m,Obj o,char *key) {
    fprintf(out,",\"%s\":",key); string_value(m,number(m,o,key),"name");
}
static double real_value(Model m,Obj o,char *key) {
    double v=0.; GET(m,o,key,&v); return v;
}
static int component(Model m,Obj o,char *key,int comp,int index) {
    int v=-1; Ema_Object_Attr_Get(m,o,key,comp,index,&v,EMAC_EOL); return v;
}
static void xy(Model m,Obj o) {
    Obj p=number(m,o,"position");
    if(p!=EMAC_NULL_OBJ_ID) fprintf(out,",\"x\":%.17g,\"y\":%.17g",real_value(m,p,"x"),real_value(m,p,"y"));
}
static void lines(Model m,Obj o,char *key) {
    PrgT_List *list=NULL;
    int i;
    if(o==EMAC_NULL_OBJ_ID) Ema_Model_Attr_Get(m,key,COMP_CONTENTS,&list,EMAC_EOL);
    else GET(m,o,key,&list);
    fprintf(out,",\"%s\":[",key);
    if(list) for(i=0;i<prg_list_size(list);i++) {
        const char *s=(const char *)prg_list_access(list,i);
        if(i) fputc(',',out);
        quoted(s?s:"");
    }
    fputc(']',out);
}
static void begin_row(const char *section,const char *model,const char *kind) {
    fprintf(out,"{\"section\":\"%s\",\"model_name\":\"%s\",\"kind\":\"%s\"",section,model,kind);
}
static void end_row(void) { fputs("}\n",out); }
static void rows(Model m,const char *section,const char *model,int type,const char *kind) {
    int i,j,n=count(m,type);
    for(i=0;i<n;i++) {
        Obj o=Ema_Object_Nth(m,type,i);
        begin_row(section,model,kind);
        if(strcmp(section,"probes")) prop(m,o,"name");
#ifdef GRAPH_V2
        if(!strcmp(kind,"stream") || !strcmp(kind,"statwire")) {
            int size=component(m,o,"path",COMP_ARRAY_SIZE);
            fputs(",\"path\":[",out);
            for(j=0;j<size;j++) {
                Obj p=EMAC_NULL_OBJ_ID;
                Ema_Object_Attr_Get(m,o,"path",COMP_ARRAY_CONTENTS(j),&p,EMAC_EOL);
                if(j) fputc(',',out);
                if(p==EMAC_NULL_OBJ_ID) fputs("null",out);
                else fprintf(out,"[%.17g,%.17g]",real_value(m,p,"x"),real_value(m,p,"y"));
            }
            fputc(']',out);
        }
#endif
        /* Object type numbers are local to each model domain. */
        if(!strcmp(kind,"rx") || !strcmp(kind,"tx")) {
            Obj c=number(m,o,"channel");
            int size=c==EMAC_NULL_OBJ_ID?0:number(m,c,"count");
            xy(m,o); fprintf(out,",\"channels\":%d",size);
            if(size>0) {
                Obj ch=channel(m,o);
                prop(m,ch,"packet formats"); fprintf(out,",\"rate\":%.17g",real_value(m,ch,"data rate"));
            }
        } else if(!strcmp(kind,"queue")) {
            Obj c=number(m,o,"subqueue"),q=EMAC_NULL_OBJ_ID;
            xy(m,o); prop(m,o,"process model");
            Ema_Object_Attr_Get(m,c,"list",COMP_ARRAY_CONTENTS(0),&q,EMAC_EOL);
            fprintf(out,",\"capacity\":%.17g",real_value(m,q,"pk capacity"));
        } else if(!strcmp(kind,"statwire")) {
            refname(m,o,"src module"); refname(m,o,"dest module"); prop(m,o,"src stat");
            fprintf(out,",\"dest stat\":%d",number(m,o,"dest stat"));
        } else if(!strcmp(kind,"processor")) {
            char proc[EMAC_STR_LEN]={0};
            xy(m,o); prop(m,o,"process model"); GET(m,o,"process model",proc);
#ifdef GRAPH_V2
            fprintf(out,",\"begin\":%d,\"end\":%d",component(m,o,"begsim intrpt",COMP_TOGGLE),component(m,o,"endsim intrpt",COMP_TOGGLE));
#endif
            if(!strcmp(proc,"simple_source")) {
                prop(m,o,"Packet Format"); prop(m,o,"Packet Size");
                fprintf(out,",\"promoted\":%d",component(m,o,"Packet Interarrival Time",COMP_PROMOTE));
            }
        } else if(!strcmp(kind,"stream")) {
            refname(m,o,"src module"); refname(m,o,"dest module");
            fprintf(out,",\"src stream\":%d,\"dest stream\":%d",number(m,o,"src stream"),number(m,o,"dest stream"));
        } else if(!strcmp(kind,"state")) {
            xy(m,o); lines(m,o,"Enter Execs"); lines(m,o,"Exit Execs");
            fprintf(out,",\"initial\":%d,\"forced\":%d",component(m,o,"initial",COMP_TOGGLE),component(m,o,"status",COMP_TOGGLE));
        } else if(!strcmp(kind,"transition")) {
            refname(m,o,"src state"); refname(m,o,"dest state"); prop(m,o,"condition"); prop(m,o,"executive");
        } else if(!strcmp(kind,"field")) {
            prop(m,o,"encoding"); fprintf(out,",\"size\":%d,\"type\":%d",number(m,o,"size"),number(m,o,"type"));
        } else if(!strcmp(kind,"assignment")) {
            char key[EMAC_STR_LEN]={0}; GET(m,o,"name",key);
            if(!strcmp(key,"packet formats")) prop(m,o,"value");
        } else if(!strcmp(kind,"node") || !strcmp(kind,"subnet")) {
            if(type==OBJ_NT_NODE_FIXED) prop(m,o,"model");
            else fprintf(out,",\"user id\":%d",number(m,o,"user id"));
            refname(m,o,"subnet");
            fprintf(out,",\"x\":%.17g,\"y\":%.17g",real_value(m,o,"x position"),real_value(m,o,"y position"));
        } else if(!strcmp(section,"network")) {
            prop(m,o,"model"); prop(m,o,"packet formats"); refname(m,o,"subnet");
            refname(m,o,"site a"); refname(m,o,"site b");
            prop(m,o,"transmitter a"); prop(m,o,"transmitter b"); prop(m,o,"receiver a"); prop(m,o,"receiver b");
            fprintf(out,",\"rate\":%.17g",real_value(m,o,"data rate"));
        } else if(!strcmp(section,"probes")) {
            if(!strcmp(kind,"link")) { prop(m,o,"link"); prop(m,o,"subnet"); }
            prop(m,o,"statistic");
        } else if(!strcmp(kind,"run")) {
            prop(m,o,"network"); prop(m,o,"probe file"); prop(m,o,"vector file");
            fprintf(out,",\"seed\":%d,\"duration\":%.17g,\"arguments\":[",number(m,o,"seed"),real_value(m,o,"duration"));
            for(j=0;j<component(m,o,"argument list",COMP_ARRAY_SIZE);j++) {
                Obj a=EMAC_NULL_OBJ_ID;
                Ema_Object_Attr_Get(m,o,"argument list",COMP_ARRAY_CONTENTS(j),&a,EMAC_EOL);
                if(j) fputc(',',out);
                fputs("{\"name\":",out); string_value(m,a,"name"); prop(m,a,"value"); fputc('}',out);
            }
            fputc(']',out);
        }
        end_row();
    }
}
static void snapshot(void) {
    int i;
    Model m;
    out=fopen(getenv("OPQ_DUMP"),"wb"); REQUIRE(out,"snapshot file");
    m=load(MOD_PROJECT,PROJECT);
    for(i=0;i<count(m,OBJ_PJ_SCENARIO);i++) {
        Obj sc=EMAC_NULL_OBJ_ID;
        Ema_Model_Attr_Get(m,"scenario",COMP_ARRAY_CONTENTS(i),&sc,EMAC_EOL);
        begin_row("project",PROJECT,"scenario"); prop(m,sc,"name"); end_row();
    }
    Ema_Model_Destroy(m);
    m=load(MOD_PK_FORMAT,FORMAT); rows(m,"packet",FORMAT,OBJ_PF_FIELD,"field"); Ema_Model_Destroy(m);
    m=load(MOD_LINK,LINK); rows(m,"link",LINK,OBJ_LNK_ATTR_ASSGN,"assignment"); Ema_Model_Destroy(m);
    for(i=0;i<2;i++) {
        const char *sec=i?"hub":"node",*name=i?HUB:NODE;
        m=load(MOD_NODE,name);
        rows(m,sec,name,OBJ_ND_PROCESSOR,"processor"); rows(m,sec,name,OBJ_ND_PT_RX,"rx");
        rows(m,sec,name,OBJ_ND_PT_TX,"tx"); rows(m,sec,name,OBJ_ND_STRM,"stream");
        Ema_Model_Destroy(m);
        sec=i?"hub_proc":"node_proc"; name=i?HUBPROC:NODEPROC;
        m=load(MOD_PROCESS,name);
        begin_row(sec,name,"code"); lines(m,EMAC_NULL_OBJ_ID,"header block"); lines(m,EMAC_NULL_OBJ_ID,"function block"); end_row();
        rows(m,sec,name,OBJ_PR_STATE,"state"); rows(m,sec,name,OBJ_PR_TRANS,"transition"); Ema_Model_Destroy(m);
    }
    for(i=0;i<LEN(runs);i++) {
        const char *name=runs[i].net;
        char net[EMAC_STR_LEN]={0};
        m=load(MOD_NETWORK,name);
        rows(m,"network",name,OBJ_NT_SUBNET_FIX,"subnet"); rows(m,"network",name,OBJ_NT_NODE_FIXED,"node");
        rows(m,"network",name,OBJ_NT_PTDUP_LINK,"link"); Ema_Model_Destroy(m);
        m=load(MOD_PROBES,name);
        Ema_Model_Attr_Get(m,"network name",COMP_CONTENTS,net,EMAC_EOL);
        begin_row("probes",name,"target"); fputs(",\"network\":",out); quoted(net); end_row();
        rows(m,"probes",name,OBJ_PB_LKPROBE,"link"); rows(m,"probes",name,OBJ_PB_GSPROBE,"global"); Ema_Model_Destroy(m);
        m=load(MOD_SIM_SEQ,name); rows(m,"sequences",name,OBJ_SEQ_RUN,"run"); Ema_Model_Destroy(m);
    }
    REQUIRE(!fclose(out),"snapshot write");
}
