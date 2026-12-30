#include <assert.h>
#include <stdio.h>
#include "control.h"
int main(void){
 int i,j,x=0;uint8_t a[8],b[8]={0};unsigned q[]={0,1,3,2,0};PID p={0};
 for(i=0;i<4;i++)x+=transition(q[i],q[i+1]);assert(x==4);
 for(i=4;i;i--)x+=transition(q[i],q[i-1]);assert(!x);puts("AB +4 -4 PASS");
 for(i=-1080;i<=1080;i++){
 encode(a,i,255,0);assert(decode(a,&x)==1&&x==i);
 for(j=0;j<64;j++){a[j/8]^=1<<(j%8);assert(!decode(a,&x));a[j/8]^=1<<(j%8);}
 }
 encode(b,1081,0,0);assert(!decode(b,&x));encode(b,-1,0,0);assert(newest(a,b,&x)==1&&x==-1);
 b[3]^=1;assert(newest(a,b,&x)==0&&x==1080);encode(b,0,0,1);assert(newest(a,b,&x)==3);
 puts("2161 positions, 138304 bit errors, range, wrap, fallback, clear PASS");
 x=0;for(j=0;j<3;j++){int t=(int[]){450,-365,0}[j];double y=x,v=0;
 for(i=0;i<1500;i++){int u=regulate(&p,t,x);assert(mag(u)<=950);v=.8*v+.2*u*.004;y+=v;x=(int)y;}
 printf("model target %d actual %d\n",t,x);assert(mag(t-x)<=1);}
}
