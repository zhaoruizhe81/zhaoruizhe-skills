/* Collect model metadata without exporting the model or its source code. */
static Obj item_at(Model m,Obj o,char *key,int i) {
    Obj id=EMAC_NULL_OBJ_ID;
    Ema_Object_Attr_Get(m,o,key,COMP_ARRAY_CONTENTS(i),&id,EMAC_EOL);
    return id;
}
static void scalar(Model m,Obj o,char *key,int type) {
    if(type==EMAC_INTEGER) fprintf(out,"%d",number(m,o,key));
    else if(type==EMAC_STRING || type==EMAC_DATAFILE) string_value(m,o,key);
    else if(type==EMAC_DOUBLE || type==EMAC_TOGGLE_DOUBLE) fprintf(out,"%.17g",real_value(m,o,key));
    else if(type==EMAC_TOGGLE) fputs(component(m,o,key,COMP_TOGGLE)?"true":"false",out);
    else fputs("null",out);
}
#ifdef GRAPH_V2
/* opnet_constants.h 14.5.A omits this from the EMA build. */
#ifndef OPC_AA_SET
#define OPC_AA_SET 2
#endif
static Obj new_props(Model m,int type) {
    Obj p=Ema_Object_Create(m,OBJ_ATTR_PROPS);
    Ema_Object_Attr_Set(m,p,"units",COMP_CONTENTS,"","comments",COMP_CONTENTS,prg_list_create(),
        "data type",COMP_CONTENTS,type,"symbol map list",COMP_INTENDED,EMAC_DISABLED,
        "flags",COMP_CONTENTS,16,EMAC_EOL);
    if(type!=EMAC_COMPOUND) Ema_Object_Attr_Set(m,p,"default value",COMP_CONTENTS_TYPE,type,EMAC_EOL);
    return p;
}
static void add_field(Model m,Obj p,int i,char *key,Obj child) {
    Obj field=Ema_Object_Create(m,OBJ_ATTR_DEF);
    SET(m,field,"name",key); SET(m,field,"group",""); SET(m,field,"properties",child);
    Ema_Object_Attr_Set(m,p,"list attribute definitions",COMP_ARRAY_CONTENTS(i),field,EMAC_EOL);
}
static void read_value(Model m,Obj o,char *key,int type,int depth) {
    int i,j,n;
    Obj arr;
    REQUIRE(depth<=5,"compound depth");
    if(type!=EMAC_COMPOUND) { scalar(m,o,key,type);return; }
    arr=number(m,o,key);
    REQUIRE(arr!=EMAC_NULL_OBJ_ID,"compound missing");
    n=number(m,arr,"count");
    REQUIRE(n>=0 && n<=64 && n==component(m,arr,"list",COMP_ARRAY_SIZE),"compound count");
    fputc('[',out);
    for(i=0;i<n;i++) {
        Obj item=item_at(m,arr,"list",i);
        int size=number(m,item,ATTR_EMA_NUM_ATTRS);
        REQUIRE(size>=0 && size<=32,"compound fields");
        if(i) fputc(',',out);
        fputc('{',out);
        for(j=0;j<size;j++) {
            char name[EMAC_STR_LEN]={0}; Obj p;
            Ema_Object_Attr_Nth(m,item,j,name);
            p=component(m,item,name,COMP_PROPS);
            REQUIRE(p!=EMAC_NULL_OBJ_ID,"compound props");
            if(j) fputc(',',out);
            quoted(name); fputc(':',out);
            read_value(m,item,name,number(m,p,"data type"),depth+1);
        }
        fputc('}',out);
    }
    fputc(']',out);
}
static void read_attribute(Model m,Obj o,char *section,char *model,char *key,int type,int builtin) {
    int promote=0;
    if(!builtin) {
        Obj p=component(m,o,key,COMP_PROPS);
        REQUIRE(p!=EMAC_NULL_OBJ_ID && number(m,p,"data type")==type,key);
        promote=component(m,o,key,COMP_PROMOTE);
    }
    begin_row(section,model,"attribute");fputs(",\"name\":",out);quoted(key);
    fputs(",\"module\":",out);string_value(m,o,"name");
    fprintf(out,",\"promote\":%d,\"value\":",promote);
    if(promote) fputs("null",out);else read_value(m,o,key,type,0);
    end_row();
}
#endif
static void properties(Model m,Obj p,int depth) {
    int i,n,type,flags;
    if(p==EMAC_NULL_OBJ_ID || depth>10) { fputs("null",out);return; }
    type=number(m,p,"data type"); flags=number(m,p,"flags");
    fprintf(out,"{\"code\":%d,\"flags\":%d",type,flags);
    prop(m,p,"public name");prop(m,p,"units");
    if(flags&1) fprintf(out,",\"low\":%.17g",real_value(m,p,"low limit"));
    if(flags&4) fprintf(out,",\"high\":%.17g",real_value(m,p,"high limit"));
    if(type==EMAC_COMPOUND) {
        fputs(",\"count\":",out);properties(m,number(m,p,"count properties"),depth+1);
        n=component(m,p,"list attribute definitions",COMP_ARRAY_SIZE);
        fputs(",\"fields\":[",out);
        for(i=0;i<n;i++) {
            Obj a=item_at(m,p,"list attribute definitions",i);
            if(i) fputc(',',out);
            fputs("{\"name\":",out);string_value(m,a,"name");prop(m,a,"group");
            fputs(",\"properties\":",out);properties(m,number(m,a,"properties"),depth+1);
            fputc('}',out);
        }
        fputc(']',out);
    } else if(type==EMAC_TOGGLE) {
        fputs(",\"default\":",out);scalar(m,p,"default value",type);
    } else if((type==EMAC_INTEGER || type==EMAC_DOUBLE || type==EMAC_STRING || type==EMAC_DATAFILE) && component(m,p,"default value",COMP_SET)==1) {
        char symbol[EMAC_STR_LEN]={0};
        Ema_Object_Attr_Get(m,p,"default value",COMP_CONTENTS_SYMBOL,symbol,EMAC_EOL);
        if(symbol[0]) { fputs(",\"default_symbol\":",out);quoted(symbol); }
        else {fputs(",\"default\":",out);scalar(m,p,"default value",component(m,p,"default value",COMP_CONTENTS_TYPE));}
    }
    n=component(m,p,"symbol map list",COMP_ARRAY_SIZE);
    fputs(",\"symbols\":[",out);
    for(i=0;i<n;i++) {
        Obj s=item_at(m,p,"symbol map list",i);
        if(i) fputc(',',out);
        fputs("{\"symbol\":",out);string_value(m,s,"symbol");fputs(",\"value\":",out);
        scalar(m,s,"value",component(m,s,"value",COMP_CONTENTS_TYPE));fputc('}',out);
    }
    fputs("]}",out);
}
static void names(Model m,int type,const char *attr,const char *label) {
    int i,n=count(m,type);
    fprintf(out,",\"%s\":[",label);
    for(i=0;i<n;i++) {
        if(i) fputc(',',out);
        string_value(m,Ema_Object_Nth(m,type,i), (char*)attr);
    }
    fputc(']',out);
}
static void catalog(void) {
    char name[EMAC_STR_LEN]={0},attr[EMAC_STR_LEN]={0};
    int i,kind=atoi(getenv("OPQ_KIND"));
    int types[]={MOD_NODE,MOD_LINK,MOD_PROCESS,MOD_PK_FORMAT,MOD_DER_NODE,MOD_DER_LINK};
    int props[]={OBJ_ND_INTF_DESC,OBJ_LNK_INTF_DESC,OBJ_PR_INTF_DESC,0,OBJ_NDDER_INTF_DESC,OBJ_LNKDER_INTF_DESC};
    int assigns[]={OBJ_ND_ATTR_ASSGN,OBJ_LNK_ATTR_ASSGN,OBJ_PR_ATTR_ASSGN,0,OBJ_NDDER_ATTR_ASSGN,OBJ_LNKDER_ATTR_ASSGN};
    REQUIRE(kind>=0 && kind<LEN(types) && strlen(getenv("OPQ_NAME"))<sizeof(name),"catalog model");
    strcpy(name,getenv("OPQ_NAME"));
    out=fopen(getenv("OPQ_DUMP"),"wb"); REQUIRE(out,"catalog file");
    {
        int n=0;
        Model m=load(types[kind],name);
        fputs("{\"name\":",out); quoted(name);
        Ema_Model_Attr_Get(m,ATTR_EMA_NUM_ATTRS,COMP_CONTENTS,&n,EMAC_EOL);
        fputs(",\"attributes\":[",out);
        for(i=0;i<n;i++) {
            Ema_Model_Attr_Nth(m,i,attr);
            if(i) fputc(',',out);
            quoted(attr);
        }
        fputc(']',out);
        fputs(",\"definitions\":[",out);
        for(i=0;i<n;i++) {
            Obj p=EMAC_NULL_OBJ_ID;
            Ema_Model_Attr_Nth(m,i,attr);
            Ema_Model_Attr_Get(m,attr,COMP_PROPS,&p,EMAC_EOL);
            if(i) fputc(',',out);
            fputs("{\"name\":",out);quoted(attr);fputs(",\"properties\":",out);
            properties(m,p,0); fputc('}',out);
        }
        fputc(']',out);
        if(kind!=3) {
            n=count(m,props[kind]);
            fputs(",\"interfaces\":[",out);
            for(i=0;i<n;i++) {
                Obj o=Ema_Object_Nth(m,props[kind],i);
                if(i) fputc(',',out);
                fputs("{\"name\":",out);string_value(m,o,"promotion name");
                fputs(",\"properties\":",out);properties(m,number(m,o,"properties"),0);fputc('}',out);
            }
            fputc(']',out);
            names(m,props[kind],"promotion name","promotions");
            names(m,assigns[kind],"name","assignments");
        }
        if(kind==0) {
            names(m,OBJ_ND_PT_RX,"name","receivers");
            names(m,OBJ_ND_PT_TX,"name","transmitters");
            names(m,OBJ_ND_PROCESSOR,"process model","processors");
            names(m,OBJ_ND_QUEUE,"process model","queues");
            names(m,OBJ_ND_STAT_INTF,"promoted name","statistics");
        } else if(kind==1) names(m,OBJ_LNK_STAT_DESC,"name","statistics");
        else if(kind==2) {
            names(m,OBJ_PR_STAT_DESC,"name","statistics");
            names(m,OBJ_PR_STATE,"name","states");
        } else if(kind==3) names(m,OBJ_PF_FIELD,"name","fields");
        else {
            Ema_Model_Attr_Get(m,"parent model",COMP_CONTENTS,name,EMAC_EOL);
            fputs(",\"parent\":",out); quoted(name);
        }
        end_row(); Ema_Model_Destroy(m);
    }
    REQUIRE(!fclose(out),"catalog write");
}
