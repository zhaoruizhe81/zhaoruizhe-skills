/* STM32F401CC, HSI 16 MHz. The same program is built for two physical nodes. */
#include <stdint.h>
#include "control.h"
#include "node.h"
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
static volatile unsigned now;
static volatile unsigned active;

static volatile uint8_t console[256];
static volatile unsigned console_rd, console_wr;
static volatile unsigned accepted, last_op;
static volatile unsigned first_pc;

void encoder(void) {
    static const int8_t step[]={0,1,-1,0,-1,0,0,1,1,0,0,-1,0,-1,1,0};
    unsigned next;
    REG(0x40013c14)=0x300;
    if (!active) return;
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
    unsigned s=HOST(0);
    if (s&0x2f) {
        unsigned c=HOST(4), n=(hw+1)&127;
        if ((s&15) || n==hr) overflow=1;
        else if (s&32) {host[hw]=c;hw=n;}
    }
    if (s&BIT(7)) {
        if (console_rd!=console_wr) {
            HOST(4)=console[console_rd];
            console_rd=(console_rd+1)&255;
        } else HOST(12)&=~BIT(7);
    }
}

int node_console(const char *line) {
    unsigned next=console_wr;
    while (*line) {
        console[next]=(uint8_t)*line++;
        next=(next+1)&255;
        if (next==console_rd) return 0;
    }
    console_wr=next;
    HOST(12)|=BIT(7);
    return 1;
}

static const char *line(unsigned ms) {
    static char buf[72];
    static unsigned n, drop, last;
    if (overflow || (n && ms-last>10000)) {drop=1;overflow=0;}
    while(hr!=hw) {
        unsigned c=host[hr]; hr=(hr+1)&127;
        last=ms;
        if(c==13 || c==10) {
            buf[n]=0;n=0;
            if(!drop && *buf) {++accepted; last_op=*buf; return buf;}
            drop=0;
        } else if(c<32 || c>126 || n>=sizeof(buf)-1) drop=1;
        else {
            if (c>='a' && c<='z') c-='a'-'A';
            buf[n++]=(char)c;
        }
    }
    return 0;
}

/* Qualify the contact pair together so a break-before-make switch never
   becomes a spurious both-active input during a transfer. */
static unsigned debounce(unsigned raw,unsigned *value,unsigned *candidate,unsigned *streak) {
    if (raw!=*candidate) {
        *candidate=raw;
        *streak=1;
    } else if (*streak<12 && ++*streak==12) *value=raw;
    return *value;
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
    static unsigned grip,grip_candidate,grip_streak;
    static unsigned home,home_candidate,home_streak;
    int u;
    unsigned pa,pb,pressed,contacts;
    if (!active) return;
    A(24)=(now&1) ? BIT(16) : BIT(0);
    if (!now) first_pc=(unsigned)__current_pc();
    pa=A(16);pb=B(16);pressed=~pb;
    ++now;receive();
    contacts=debounce(pressed&(BIT(5)|BIT(8)),&grip,&grip_candidate,&grip_streak);
    in.master=MASTER; in.pos=count;
    in.home=debounce((pressed>>3)&1,&home,&home_candidate,&home_streak);
    in.limit=((pressed>>4)&1) | bad_phase;
    /* A home contact held before power-on cannot establish a new zero. */
    if(now==12 && in.home) dc_lock(DC_HOME);
    in.closed=(contacts>>5)&1; in.opened=(contacts>>8)&1;in.trip=(pb>>15)&1;
    control(&in,&out,line(now));
    if(out.zero) {
        __disable_irq();
        count-=in.pos;
        __enable_irq();
        in.pos=0;
    }
    u=out.stop ? 0 : out.drive;
    /* Bench-only disturbance inputs act downstream of the controller. */
    if(pa&BIT(7)) u=u/3;
    if(pb&BIT(12)) u=0;
    if(u>1000) u=1000;
    if(u< -1000) u=-1000;
    A(24)=out.stop ? BIT(15) : BIT(31);
    B(24)=(u>0 ? 0x20001u : u<0 ? 0x10002u : 0x30000u) |
          BIT(out.tx.clamp?9:25) | BIT((out.tx.alarm || out.tx.fault)?10:26);
    T(52)=u ? (u<0 ? -u : u) : 1000;
    if(now%5==1) transmit(pa);
}

void node_init(void) {
    /* Reset clock tree: HSI 16 MHz, APB1/APB2 undivided. */
    R(48)|=3; R(64)|=BIT(1)|BIT(17); R(68)|=BIT(4)|BIT(14);
    (void)R(68);
    A(32)=0x02007700; B(32)=0x77000000;
    /* Inputs are driven or pulled by the circuit, including test inputs. */
    A(12)=0; B(12)=0;
    A(0)=BIT(30)|BIT(13)|BIT(7)|BIT(5)|1;
#if NODE == 1
    B(24)=BIT(13)|BIT(14);
    B(4)=BIT(13)|BIT(14);
    B(0)=BIT(28)|BIT(26)|BIT(20)|BIT(18)|BIT(15)|BIT(13)|BIT(2)|1;
#else
    B(0)=BIT(20)|BIT(18)|BIT(15)|BIT(13)|BIT(2)|1;
#endif
    T(40)=15; T(44)=999; T(52)=1000; T(24)=104; T(20)=1; T(32)=1; T(0)=129;
    LINK(8)=139; HOST(8)=1667;
    LINK(12)=HOST(12)=0x202c;
    phase=(A(16)>>8)&3;
    REG(0x40013c08)=REG(0x40013c0c)=0x300;
    REG(0x40013c14)=0x300;
    REG(0x40013c00)=0x300;
    REG(0xe000e100)=BIT(23); REG(0xe000e104)=BIT(5)|BIT(6);
    init_control(MASTER);
    active=1;
#ifndef DEMO_RTOS
    REG(0xe000ed20)=0x80000000;
    REG(0xe000e014)=15999; REG(0xe000e018)=0; REG(0xe000e010)=7;
#endif
}

#if NODE == 1
typedef struct {
    int master_pos, slave_pos, offset, age;
    int mode, master_fault, slave_fault, master_flags, slave_flags;
    int clamp, alarm, demo, auto_home, pins;
    unsigned ms;
} Display;

static void snapshot(Display *d) {
    const volatile Peer *m=&out.tx, *s=&in.peer;
    const volatile DualControl *control_state=&dc;
    __disable_irq();
    d->pins=(int)B(16);
    d->ms=now;
#ifdef COPY_PEER
    Peer master_copy=out.tx, slave_copy=in.peer;
    m=&master_copy; s=&slave_copy;
#endif
    d->master_pos=m->pos;
    d->slave_pos=s->pos;
    d->offset=control_state->offset;
    d->age=((const volatile Input *)&in)->age;
    d->mode=m->mode;
    d->master_fault=m->fault;
    d->slave_fault=s->fault;
    d->master_flags=m->flags;
    d->slave_flags=s->flags;
    d->clamp=m->clamp;
    d->alarm=m->alarm|s->alarm;
    d->demo=control_state->demo;
    d->auto_home=control_state->auto_home;
    __enable_irq();
}

static char *append(char *p,const char *text) {
    while (*text) *p++=*text++;
    *p=0;
    return p;
}

static char *number(char *p,int value) {
    static const unsigned places[]={10000,1000,100,10,1};
    unsigned magnitude, i;
    *p++=value<0 ? '-' : '+';
    magnitude=(unsigned)(value<0 ? -value : value);
    if (magnitude>99999) magnitude=99999;
    for (i=0;i<sizeof places/sizeof places[0];++i) {
        char digit='0';
        while (magnitude>=places[i]) {magnitude-=places[i];++digit;}
        *p++=digit;
    }
    *p=0;
    return p;
}

static char grip_status(int flags) {
    unsigned bits=(unsigned)flags&(DC_CLOSED|DC_OPEN);
    if (bits==DC_CLOSED) return 'C';
    if (bits==DC_OPEN) return 'O';
    return bits ? 'X' : '-';
}

static const char *guidance(const Display *d) {
    int both=d->master_flags&d->slave_flags;
    if (d->age>=DC_LINK_MS) return "CHECK LINK";
    if (d->master_fault || d->slave_fault) {
        if (!(d->pins&BIT(4))) return "RELEASE K2";
        if (!(d->pins&BIT(3))) return "RELEASE K1";
        if (d->slave_fault==DC_LIMIT && !(both&DC_RECOVER)) return "CHECK K6";
        if (d->slave_fault==DC_HOME && !(both&DC_RECOVER)) return "CHECK K5";
        if (both&DC_RECOVER) return "SEND U";
        return "CLEAR FAULT";
    }
    if (d->mode==DC_SEEK) return "PRESS K1 MASTER";
    if (d->mode==DC_WAIT) return "PRESS K5 SLAVE";
    if (d->mode==DC_RUN) return d->demo ? "G ENDS LOOP" : "RUNNING";
    if (d->mode==DC_IDLE) return d->auto_home ? "OPEN BOTH" : "SEND H OR G";
    if (d->mode==DC_READY) {
        if (d->clamp && !(both&DC_CLOSED)) return "CLOSE BOTH";
        if (!d->clamp && !(both&DC_OPEN)) return "OPEN BOTH";
        return d->clamp ? "SEND G M OR O" : "SEND G OR C";
    }
    return "WAIT";
}

static void render(const Display *d,char lines[DISPLAY_ROWS][DISPLAY_COLS+1]) {
    int live=d->age<DC_LINK_MS;
    int offset=d->offset;
    char *p;
    if (offset < -90 || offset > 90) offset=0;
    p=number(append(lines[0],"M"),d->master_pos);
    p=append(p," S");
    if (live) number(p,d->slave_pos);
    else append(p,"------");
    p=append(lines[1],"E");
    if (live) p=number(p,d->slave_pos-d->master_pos-offset);
    else p=append(p,"------");
    if (d->alarm && live) append(p," ALARM");
    p=append(lines[2],"GRIP ");
    *p++=grip_status(d->master_flags);
    *p++=live ? grip_status(d->slave_flags) : '-';
    p=append(p," F");
    *p++=(char)('0'+d->master_fault);
    *p++=live ? (char)('0'+d->slave_fault) : '-';
    *p=0;
    append(lines[3],guidance(d));
}

static void uart_status(char lines[DISPLAY_ROWS][DISPLAY_COLS+1]) {
    unsigned i, next=console_wr;
    unsigned free=(console_rd-next-1)&255;
    if (free<DISPLAY_ROWS*(DISPLAY_COLS+1)+12) return;
    for (i=0;i<DISPLAY_ROWS;++i) {
        const char *p=lines[i];
        while (*p) {console[next]=(uint8_t)*p++;next=(next+1)&255;}
        console[next]=(i==DISPLAY_ROWS-1 && !accepted) ? '\r' : '|'; next=(next+1)&255;
    }
    if (accepted) {
        unsigned k; char marker[10];
        number(append(marker,"#"),accepted);
        console[next]=last_op; next=(next+1)&255;
        for (k=0;marker[k];++k) {console[next]=marker[k];next=(next+1)&255;}
        console[next]='\r'; next=(next+1)&255;
    }
    console[next]='\n';
    console_wr=(next+1)&255;
    HOST(12)|=BIT(7);
}
#endif

void node_foreground(void) {
    static unsigned sent_pc;
    if (!sent_pc && first_pc) {
        char line[]="@PC 00000000\r\n";
        unsigned i, addr=first_pc;
        for(i=0;i<8;++i) {line[11-i]="0123456789ABCDEF"[addr&15];addr>>=4;}
        sent_pc=node_console(line);
    }
#if NODE == 1
    static unsigned next_display=40, next_console=40;
    static char lines[DISPLAY_ROWS][DISPLAY_COLS+1];
    Display d;
    if ((int32_t)(now-next_display)>=0) {
        snapshot(&d);
        render(&d,lines);
        next_display=d.ms+200;
        if ((int32_t)(d.ms-next_console)>=0) {
            uart_status(lines);
            next_console=d.ms+200;
        }
    }
    if (now>=40) oled_service(now,lines);
#endif
#ifndef DEMO_RTOS
    __wfi();
#endif
}

void node_banner(void) {
#if NODE == 1
    node_console("MASTER READY UART\r\n");
#else
    node_console("SLAVE READY UART\r\n");
#endif
}

#ifndef DEMO_RTOS
int main(void) {
#ifdef DIV_START
    static volatile unsigned long long cycles=16000000u, baud=9600u;
    static volatile unsigned long long divisor;
    divisor=cycles/baud;
    if (divisor!=1666) for (;;) __wfi();
#endif
    node_init();
    node_banner();
#ifdef QUIET_START
    HOST(12)=0; LINK(12)=0; REG(0xe000e010)=0;
    for (;;) __wfi();
#endif
    for (;;) node_foreground();
}
#endif
