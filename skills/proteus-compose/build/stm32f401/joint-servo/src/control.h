#include <stdint.h>
#define TRAVEL 1080
#define CPR 360
typedef struct {int integral,last;} PID;
static int clamp(int a,int lim){return a>lim?lim:a<-lim?-lim:a;}
static int mag(int a){return a<0?-a:a;}
static int transition(unsigned old,unsigned now){
 static const signed char step[]={0,1,-1,0,-1,0,0,1,1,0,0,-1,0,-1,1,0};
 return step[(old<<2)|now];
}
static int regulate(PID *p,int target,int pos){
 int e=target-pos,delta=pos-p->last,u;
 p->last=pos;
 if(mag(e)<=1){p->integral=0;return 0;}
 if(mag(e)<30)p->integral=clamp(p->integral+e,600);else p->integral=0;
 u=12*e+p->integral/12-52*delta;
 return clamp(u+(mag(e)<18?0:u>0?240:u<0?-240:0),950);
}
static uint8_t crc(const uint8_t *a){
 unsigned i,j;uint8_t s=0xff;
 for(i=0;i<7;i++){s^=a[i];for(j=0;j<8;j++)s=(s&128)?(s<<1)^7:s<<1;}
 return s;
}
/* Whole revolutions use floor division. Byte 5 is the signed zero trim;
   byte 6 describes the calibrated lines per turn, before x4 decoding. */
static void encode(uint8_t *a,int x,unsigned seq,int clear){
 int r=(x%CPR+CPR)%CPR;
 a[0]=clear?0xc1:0xa5;a[1]=seq;a[2]=(x-r)/CPR;a[3]=r;a[4]=r>>8;a[5]=0;a[6]=CPR/4;a[7]=crc(a);
}
static int decode(const uint8_t *a,int *x){
 int r=a[3]+256*a[4],v=(int8_t)a[2]*CPR+r+(int8_t)a[5];
 if(crc(a)!=a[7] || r>=CPR || mag(v)>TRAVEL || a[6]!=CPR/4 || a[5]!=0)return 0;
 if(a[0]==0xc1)return 2;
 if(a[0]!=0xa5)return 0;
 *x=v;return 1;
}
static int newest(uint8_t *a,uint8_t *b,int *x){
 int v,w,sa=decode(a,&v),sb=decode(b,&w);
 if(sb&&(!sa||(uint8_t)(b[1]-a[1])<128)){if(sb==1)*x=w;return sb==1?1:3;}
 if(sa==1)*x=v;
 return sa==1?0:sa==2?2:-1;
}
