/* STM32F401CC, HSI 16 MHz. The same program is built for two physical nodes. */
#include <stdint.h>
#include "control.h"
#define REG(a) (*(volatile uint32_t *)(a))
#define A(o) REG(0x40020000u+(o))
#define B(o) REG(0x40020400u+(o))
#define R(o) REG(0x40023800u+(o))
#define T(o) REG(0x40000400u+(o))
#define LINK(o) REG(0x40011000u+(o))
#define HOST(o) REG(0x40004400u+(o))
#define BIT(i) (1u<<(i))
#define MASTER (NODE==1)

static volatile int count;
static unsigned phase;
static volatile unsigned bad_phase;
static volatile uint8_t rx[128], host[128], tx[20];
static volatile unsigned rd, wr, hr, hw, pos=20, overflow;
static uint8_t seq, ack=255;
static Input in;
static Output out;

void encoder(void) {
    static const int8_t step[]={0,1,-1,0,-1,0,0,1,1,0,0,-1,0,-1,1,0};
    unsigned next;
    REG(0x40013c14)=0x300;
    next=(A(16)>>8)&3;
    if ((phase^next)==3) bad_phase=1;
    count+=step[phase*4+next];
    phase=next;
}

void link_irq(void) {
    unsigned s=LINK(0);
    if(s&0x2f) {
        unsigned c=LINK(4), n=(wr+1)&127;
        if(!(s&15) && n!=rd) {rx[wr]=c; wr=n;}
    }
    if((s&128) && pos<20) {
        LINK(4)=tx[pos++];
        if(pos==20) LINK(12)&=~128u;
    }
}

void host_irq(void) {
    unsigned s=HOST(0), c=HOST(4), n=(hw+1)&127;
    if((s&15) || n==hr) overflow=1;
    else if(s&32) {host[hw]=c;hw=n;}
}

static const char *line(unsigned ms) {
    static char buf[72];
    static unsigned n, drop, last;
    if (overflow || (n && ms-last>60)) {drop=1;overflow=0;}
    while(hr!=hw) {
        unsigned c=host[hr]; hr=(hr+1)&127;
        last=ms;
        if(c==13) {
            buf[n]=0;n=0;
            if(!drop) return buf;
            drop=0;
        } else if(c<32 || c>126 || n>=sizeof(buf)-1) drop=1;
        else buf[n++]=c;
    }
    return 0;
}

static int word(const uint8_t *p) {return (int16_t)(p[0]+256*p[1]);}
static void put(unsigned i,int x) {tx[i]=x;tx[i+1]=(uint16_t)x>>8;}

static void transmit(unsigned pins) {
    unsigned i,sum=0;
    const Peer *p=&out.tx;
    if(pos<20 || (pins&BIT(4))) return;
    tx[0]=165;tx[1]=90;tx[2]=NODE;tx[3]=seq++;
    put(4,in.pos); put(6,p->vel); put(8,p->target); put(10,p->offset);
    tx[12]=p->mode;tx[13]=p->fault;tx[14]=p->clamp;
    tx[15]=p->alarm;tx[16]=p->flags;tx[17]=ack;
    for(i=0;i<18;i++) sum+=tx[i];
    tx[18]=sum+((pins>>5)&1);tx[19]=10;
    pos=0;LINK(12)|=128;
}

static void receive(void) {
    static uint8_t b[20];
    static unsigned n,seen;
    unsigned i,sum,c;
    Peer *p=&in.peer;
    in.fresh=0;
    if(in.age<60000) ++in.age;
    while(rd!=wr) {
        c=rx[rd];rd=(rd+1)&127;
        if(!n && c!=165) continue;
        if(n==1 && c!=90) {n=(c==165);continue;}
        b[n++]=c;
        if(n<20) continue;
        n=0;sum=0;
        for(i=0;i<18;i++) sum+=b[i];
        if(c!=10 || b[2]!=3-NODE || (sum&255)!=b[18]) continue;
        if(seen && (ack==b[3] || (in.age<30 && (uint8_t)(b[3]-ack)>127))) continue;
        ack=b[3];seen=1;in.age=0;in.fresh=1;
        p->pos=word(b+4);p->vel=word(b+6);p->target=word(b+8);p->offset=word(b+10);
        p->mode=b[12];p->fault=b[13];p->clamp=b[14];p->alarm=b[15];p->flags=b[16];
    }
}

void tick(void) {
    static unsigned ms;
    int u;
    unsigned pa=A(16),pb=B(16),pressed=~pb;
    ++ms;receive();
    in.master=MASTER; in.pos=count;
    in.home=(pressed>>3)&1; in.limit=((pressed>>4)&1) | bad_phase;
    in.closed=(pressed>>5)&1; in.opened=(pressed>>8)&1;in.trip=(pb>>15)&1;
    control(&in,&out,line(ms));
    if(out.zero) {count-=in.pos;in.pos=0;}
    u=out.stop ? 0 : out.drive;
    /* Bench-only disturbance inputs act downstream of the controller. */
    if(pa&BIT(7)) u=u/3;
    if(pb&BIT(12)) u=0;
    if(u>1000) u=1000;
    if(u< -1000) u=-1000;
    A(24)=out.stop ? BIT(15) : BIT(31);
    B(24)=(u>0 ? 0x20001u : u<0 ? 0x10002u : 0x30000u) |
          BIT(out.tx.clamp?9:25) | BIT(out.tx.alarm?10:26);
    T(52)=u ? (u<0 ? -u : u) : 1000;
    if(ms%5==1) transmit(pa);
}

int main(void) {
    R(48)|=3; R(64)|=BIT(1)|BIT(17); R(68)|=BIT(4)|BIT(14);
    A(32)=0x02007700; B(32)=0x77000000;
    /* The fixture drives the four test inputs at both levels. */
    A(12)=0; B(12)=0;
    A(0)=BIT(30)|BIT(13)|BIT(7)|BIT(5);
    B(0)=BIT(20)|BIT(18)|BIT(15)|BIT(13)|BIT(2)|1;
    T(40)=15; T(44)=999; T(52)=1000; T(24)=104; T(20)=1; T(32)=1; T(0)=129;
    LINK(8)=139;HOST(8)=1667;
    LINK(12)=HOST(12)=0x202c;
    phase=(A(16)>>8)&3;
    REG(0x40013c08)=REG(0x40013c0c)=0x300;
    REG(0x40013c00)=0x300;
    REG(0xe000e100)=BIT(23);REG(0xe000e104)=BIT(5)|BIT(6);
    init_control(MASTER);
    REG(0xe000ed20)=0x80000000;
    REG(0xe000e014)=15999;REG(0xe000e018)=0;REG(0xe000e010)=7;
    for(;;) __wfi();
}
