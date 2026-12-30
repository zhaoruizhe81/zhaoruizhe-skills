#include "control.h"
#include "font.h"
#include "bus.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
enum {BOOT, SEEK, TRACK, LOCK, FAULT};
static volatile int pos,mode,target,pwm,adc,trip,limit,home,origin,buttons,blocked;
static PID pid;
static int slot=-1,stored,valid,restored,ioerr;
static unsigned seq;
static char rx[32];static volatile unsigned head,tail;
void USART2_IRQHandler(void){
 unsigned status=USART2->SR;char ch=USART2->DR;
 if((status&32)&&((head+1)%32!=tail)){rx[head]=ch;head=(head+1)%32;}
}
static unsigned lastAB;
void EXTI9_5_IRQHandler(void){
 unsigned ab;EXTI->PR=0x300;ab=(GPIOA->IDR>>8)&3;
 pos+=transition(lastAB,ab);lastAB=ab;
}
static void drive(int u){
 pwm=u;
 PB->BSRR=u>0?0x20001:u<0?0x10002:0x30000;
 TIM3->CCR1=u?mag(u):1000; /* Both bridge inputs low: dynamic brake. */
}
static void uart(const char *s){while(*s&&!trip){while(!(USART2->SR&128)){}USART2->DR=*s++;}}
static void hardware(void){
 PB->OTYPER|=0x3c0;PB->BSRR=0x3c0;lastAB=(GPIOA->IDR>>8)&3;
 NVIC_EnableIRQ(EXTI9_5_IRQn);HAL_TIM_PWM_Start(&htim3,TIM_CHANNEL_1);
 ADC1->CR2|=1;HAL_Delay(3);ADC1->CR2|=B(30);
}
static void hold(int x){target=x;pid.last=x;pid.integral=0;drive(0);}
void joint_tick(void){
 static unsigned ticks,keys,prev,quiet,elapsed;static int prevpos;
 unsigned pins;int u,x;
 if(mode==BOOT)return;
 pins=~PB->IDR;adc=ADC1->DR;ADC1->CR2|=B(30);
 if(adc<2300&&mode!=LOCK){trip=mode==TRACK?1:2;mode=LOCK;drive(0);return;}
 if(mode==LOCK||mode==FAULT)return;
 if((pins&8)&&!home){home=1;mode=TRACK;pos=0;hold(0);origin=1;blocked=0;}
 if(!(pins&8))home=0;
 x=pos;
 if((pins&16)&&(pwm<0||target<x||mode==SEEK)){blocked=-1;limit=-1;hold(x);if(mode==SEEK)mode=FAULT;}
 if((pins&32)&&(pwm>0||target>x)){blocked=1;limit=1;hold(x);}
 if(++ticks%10)return;
 if(keys==(pins&0x7000)){buttons|=keys&~prev;prev=keys;}keys=pins&0x7000;
 if(mode==SEEK){if(++elapsed>1200){mode=FAULT;drive(0);return;}u=-360;}
 else {
 elapsed=0;u=regulate(&pid,target,x);
 if((u<0&&(blocked<0||(pins&16)||x<=-TRAVEL))||(u>0&&(blocked>0||(pins&32)||x>=TRAVEL)))u=0;
 }
 if(x!=prevpos||mag(u)<350)quiet=0;prevpos=x;
 if(++quiet>80){mode=FAULT;u=0;}drive(u);
}
static int save(int clear){
 uint8_t a[8];int x=pos,next=slot==0?1:0;
 if(!clear&&mag(x)>TRAVEL){ioerr=1;return 0;}
 encode(a,clear?0:x,seq+1,clear);ioerr=!writepage(next*8,a);
 if(!ioerr){slot=next;seq=a[1];stored=x;valid=!clear;}return !ioerr;
}
static void boot(void){
 uint8_t a[8]={0},b[8]={0};int x=0,s,ra,rb;
 mode=BOOT;drive(0);blocked=origin=limit=home=trip=buttons=0;
 ra=readpage(0,a);rb=readpage(8,b);ioerr=!(ra&&rb);s=newest(a,b,&x);
 slot=s<0?-1:s%2;seq=s<0?0:slot?b[1]:a[1];valid=restored=(s==0||s==1)&&!ioerr;
 pos=stored=valid?x:0;hold(pos);mode=valid?TRACK:SEEK;
 uart(valid?"CRC OK  RESTORED\r\n":"NO VALID FRAME  SEEK HOME K1\r\n");
}
static const char *state(void){return mode==SEEK?"HOME":mode==FAULT?"FAULT":mode==LOCK?"LOCK":blocked<0?"MIN":blocked>0?"MAX":"RUN";}
static void query(void){
 char s[80];int x=pos,r=(x%360+360)%360;
 sprintf(s,"%s POS %d TURN %d DEG %d SET %d PWM %d ADC %d\r\n",state(),x,(x-r)/360,r,target,pwm,adc);uart(s);
}
static int different(const volatile char *a,const volatile char *b){
 while(*a&&*a==*b){a++;b++;}return *a!=*b;
}
static void command(char *s){
 long t;char *end;
 if(!different(s,"Q")){query();return;}
 if(!different(s,"R")&&adc>=2300&&!pwm){boot();query();return;}
 if(mode!=TRACK){uart("INTERLOCK\r\n");return;}
 if(!different(s,"C")){hold(pos);restored=0;uart(save(1)?"CLEARED\r\n":"WRITE FAIL\r\n");return;}
 t=strtol(s,&end,10);
 if(end==s||*end||t>TRAVEL||t< -TRAVEL){uart("RANGE -1080 TO 1080\r\n");return;}
 if((blocked<0&&t<pos)||(blocked>0&&t>pos)){uart("LIMIT BLOCK\r\n");return;}
 if((blocked<0&&t>pos)||(blocked>0&&t<pos))blocked=0;
 target=t;query();
}
static void display(void){
 static char cache[4][22];static unsigned i;char s[32];int x=pos,r=(x%360+360)%360;
 switch(i){case 0:sprintf(s,"POS %d SET %d",x,target);break;
 case 1:sprintf(s,"TURN %d DEG %d",(x-r)/360,r);break;
 case 2:sprintf(s,"EE %s REC %d",ioerr?"FAIL":valid?"OK":"EMPTY",restored);break;
 default:sprintf(s,"%s ADC %d",state(),adc);}
 if(different(cache[i],s)){text(i*2,s);strcpy(cache[i],s);}i=(i+1)%4;
}
static void joint_run(void){
 char s[16],ch;unsigned n=0,tm=0,refresh=0,k;
 hardware();NVIC_EnableIRQ(USART2_IRQn);USART2->CR1|=32;
 panel();uart("JOINT 9600  Q C R / ANGLE\r\n");boot();
 for(;;){
 if(trip){k=trip;trip=0;if(k==1)uart(save(0)?"LOW VOLT SAVED\r\n":"LOW VOLT WRITE FAIL\r\n");else uart("LOW VOLT NO ZERO\r\n");query();}
 if(origin&&mode==TRACK){origin=0;restored=0;uart(save(0)?"HOME ZERO SAVED\r\n":"HOME WRITE FAIL\r\n");}
 if(limit){uart(limit<0?"MIN STOP\r\n":"MAX STOP\r\n");limit=0;}
 PB->BSRR=B(ioerr||mode==FAULT||mode==LOCK||blocked?10:26);
 while(head!=tail&&!trip){ch=rx[tail];tail=(tail+1)%32;
 if(ch=='\r'||ch=='\n'){if(n){s[n]=0;command(s);n=0;}}
 else if(n<14){s[n++]=(ch>='a'&&ch<='z')?ch-32:ch;
 if(n==1&&(s[0]=='Q'||s[0]=='R'||s[0]=='C')){s[1]=0;command(s);n=0;}}}
 k=buttons;buttons=0;if(k&0x4000)command("C");else if(k){sprintf(s,"%d",target+((k&4096)?90:-90));command(s);}
 if(HAL_GetTick()-tm>=500){tm=HAL_GetTick();if(mode==TRACK&&mag(pos-stored)>5)save(0);}
 if(HAL_GetTick()-refresh>=40){refresh=HAL_GetTick();display();}
 __WFI();
 }
}
