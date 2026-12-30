#define B(n) (1u<<(n))
#define PB GPIOB
#define OLED 6
#define EE 8
static void waitbus(void){volatile unsigned n=6;while(n--)__NOP();}
static void line(int n,int high){PB->BSRR=high?B(n):B(n+16);if(n>=EE){waitbus();waitbus();}}
static void start(int n){line(n+1,1);line(n,1);line(n+1,0);line(n,0);}
static void stop(int n){line(n+1,0);line(n,1);line(n+1,1);}
static int send(int n,int v){
 int m,ack;for(m=128;m;m>>=1){line(n+1,v&m);line(n,1);line(n,0);}
 line(n+1,1);line(n,1);ack=!(PB->IDR&B(n+1));line(n,0);return ack;
}
static int receive(int n,int last){
 int j,v=0;line(n+1,1);for(j=0;j<8;j++){line(n,1);v=2*v+!!(PB->IDR&B(n+1));line(n,0);}
 line(n+1,last);line(n,1);line(n,0);line(n+1,1);return v;
}
static int readpage(int addr,uint8_t *a){
 int i,ok;start(EE);ok=send(EE,0xa0)&&send(EE,addr);start(EE);ok=ok&&send(EE,0xa1);
 if(ok)for(i=0;i<8;i++)a[i]=receive(EE,i==7);stop(EE);return ok;
}
static int writepage(int addr,uint8_t *a){
 uint8_t b[8];int i,ok;unsigned t;
 start(EE);ok=send(EE,0xa0)&&send(EE,addr);for(i=0;i<8&&ok;i++)ok=send(EE,a[i]);stop(EE);
 if(!ok)return 0;
 t=HAL_GetTick();do{start(EE);ok=send(EE,0xa0);stop(EE);}while(!ok&&HAL_GetTick()-t<12);
 if(!ok||!readpage(addr,b))return 0;
 for(i=0;i<8;i++)if(a[i]!=b[i])return 0;
 return 1;
}
static void text(int row,const char *s){
 int j,c;start(OLED);send(OLED,0x78);send(OLED,0);send(OLED,0xb0+row);send(OLED,0);send(OLED,16);stop(OLED);
 start(OLED);send(OLED,0x78);send(OLED,64);
 for(j=0;j<21;j++){
 c=*s;if(c)s++;
 if(c>='A'&&c<='Z')c=c-'A'+10;else if(c>='0'&&c<='9')c-='0';else c=c=='-'?36:37;
 for(int k=0;k<5;k++)send(OLED,font[c][k]);send(OLED,0);
 }send(OLED,0);send(OLED,0);stop(OLED);
}
static int panel(void){
 static const uint8_t cmd[]={174,213,128,168,63,211,0,64,141,20,32,2,161,200,218,18,129,127,217,241,219,64,164,166,46,175};
 int i,ok;start(OLED);ok=send(OLED,120);send(OLED,0);for(i=0;i<sizeof cmd;i++)send(OLED,cmd[i]);stop(OLED);return ok;
}
