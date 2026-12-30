#ifndef JOINT_RELIABLE_H
#define JOINT_RELIABLE_H

#include "control.h"
#include <stdio.h>
#include <string.h>
#ifndef JOINT_HOST
#include "font.h"
#include "bus.h"
#endif

enum { BOOT, SEEK, TRACK, LOCK, FAULT };
enum { OK_RUN, AB_JUMP, ONE_PHASE, NO_EDGES, SEEK_TIME, SEEK_LIMIT, BOTH_LIMITS, COUNT_RANGE, STORAGE };
enum { HOME_PIN=8, MIN_PIN=16, MAX_PIN=32, KEYS=0x7000, DANGER=0x7038 };
enum { EV_ZERO=1, EV_MIN=2, EV_MAX=4, EV_FAULT=8, EV_BAD=16, EV_ARM=32 };
enum { TRIP_ADC=2300, RESET_ADC=2600, STABLE_MS=250, STILL_MS=100, FRAME_MS=1000 };

/* All cross-context updates use the same short PRIMASK critical sections.
   All EEPROM, display, formatting and TX work stays in foreground. */
static unsigned enter_irq(void) {
    unsigned mask = __get_PRIMASK();
    __disable_irq();
    return mask;
}

static volatile int mode, raw, target, pwm, adc, blocked, fault, home, tripRaw;
static volatile unsigned epoch, events, trip, stable, lastAB, lastPhase, samePhase;
static volatile unsigned jumps, singles, missed, quiet, elapsed, keys, previous, divider;
static volatile int proof;
static volatile unsigned edgeCount, gap, priorGap;
static volatile unsigned still, guarded;
static volatile Calibration cal = {DEFAULT_PPR, 0};
static PID pid;
static int slot=-1, calSlot=-1, stored, valid, restored, ioerr;
static unsigned seq, calSeq;

static void drive(int u) {
    pwm = u;
    PB->BSRR = u>0 ? 0x20001 : u<0 ? 0x10002 : 0x30000;
    TIM3->CCR1 = u ? mag(u) : 1000;
}

static void hold(int x) {
    target=x; pid.last=x; pid.integral=0;
    drive(0);
}

static void change_mode(int next) {
    ++epoch;
    mode=next; stable=still=0; quiet=elapsed=divider=0;
    samePhase=lastPhase=gap=priorGap=0; proof=0;
    keys=previous=0;
    events &= ~(KEYS|EV_ZERO|EV_ARM);
    drive(0);
}

static void fail(int why) {
    if (mode!=LOCK && mode!=FAULT) change_mode(FAULT);
    fault=why;
    stable=0; proof=0;
    events |= EV_FAULT;
}

static int ready(void) {
    int encoder = fault==AB_JUMP || fault==ONE_PHASE || fault==NO_EDGES || fault==COUNT_RANGE;
    return !trip && !pwm && adc>=RESET_ADC && stable>=STABLE_MS && !(~PB->IDR & DANGER)
        && (!encoder || mag(proof)>=4);
}

void EXTI9_5_IRQHandler(void) {
    unsigned mask = enter_irq(), ab, phase;
    int step;
    EXTI->PR=0x300;
    ab=(GPIOA->IDR>>8)&3;
    phase=lastAB^ab; step=transition(lastAB,ab); lastAB=ab;
    if (phase && mode!=BOOT) {
        stable=still=0;
        if (phase==3) {
            ++jumps; ++missed;
            fail(AB_JUMP);
        } else {
            ++edgeCount;
            if (mag(raw+step) > MAX_RAW) fail(COUNT_RANGE);
            else raw += step;
            if (mode==LOCK || mode==FAULT) {
                if (step*proof<0) proof=0;
                proof=clamp(proof+step,4);
            } else {
                samePhase = phase==lastPhase ? samePhase+1 : 1;
                lastPhase=phase;
                if (samePhase>=8 && pwm) { ++singles; fail(ONE_PHASE); }
                /* Timing alone is ambiguous. Record gaps without inventing steps. */
                if (mag(pwm)>=350 && priorGap>=2 && gap>3*priorGap) ++missed;
                priorGap=gap; gap=0; quiet=0;
            }
        }
    }
    __set_PRIMASK(mask);
}

static void tick_locked(unsigned pins) {
    int x, u;
    adc=ADC1->DR;
    ADC1->CR2 |= B(30);
    if (adc<TRIP_ADC && mode!=LOCK) {
        tripRaw=raw;
        trip=mode!=TRACK ? 2 : (!pwm && still>=STILL_MS) ? 1 : 3;
        change_mode(LOCK);
        return;
    }
    if (adc<RESET_ADC || (pins&DANGER) || pwm) stable=0;
    else if (stable<STABLE_MS) ++stable;
    if (mode==LOCK || mode==FAULT) return;
    if (pwm) still=0;
    else if (still<STILL_MS) ++still;
    if ((pins&48)==48) { fail(BOTH_LIMITS); return; }
    if (mode==SEEK && (pins&MIN_PIN)) { events|=EV_MIN; fail(SEEK_LIMIT); return; }
    if ((pins&HOME_PIN) && !home && !(pins&48)) {
        home=1; blocked=0; raw=0;
        change_mode(TRACK); hold(cal.trim); events|=EV_ZERO;
    }
    if (!(pins&HOME_PIN)) home=0;
    x=degrees(raw,&cal);
    if ((pins&MIN_PIN) && (pwm<0 || target<x)) { blocked=-1; events|=EV_MIN; hold(x); }
    if ((pins&MAX_PIN) && (pwm>0 || target>x)) { blocked=1; events|=EV_MAX; hold(x); }
    if (gap<60000) ++gap;
    if (mag(pwm)<350) quiet=0;
    else if (++quiet>=800) { fail(NO_EDGES); return; }
    if (++divider<10) return;
    divider=0;
    if (keys==(pins&KEYS)) { events|=keys&~previous; previous=keys; }
    keys=pins&KEYS;
    if (mode==SEEK) {
        if (++elapsed>1200) { fail(SEEK_TIME); return; }
        u=-360;
    } else {
        u=regulate(&pid,target,x);
        if ((u<0 && (blocked<0 || (pins&MIN_PIN) || x<=-TRAVEL)) ||
            (u>0 && (blocked>0 || (pins&MAX_PIN) || x>=TRAVEL))) u=0;
        if (u && !guarded) { events|=EV_ARM; u=0; }
    }
    if (u) still=0;
    drive(u);
}

void joint_tick(void) {
    unsigned mask=enter_irq();
    if (mode!=BOOT) tick_locked(~PB->IDR);
    __set_PRIMASK(mask);
}

/* Only complete frames are published. An error consumes the entire remainder
   through the next clean delimiter, even if space becomes available sooner. */
enum { FRAME_SLOTS=8, FRAME_BYTES=16 };
typedef struct { char text[FRAME_BYTES]; unsigned generation, eligible; } Frame;
static volatile Frame rx[FRAME_SLOTS];
static volatile unsigned head, tail, rxErrors, drops, rxFlags;
static unsigned used, dirty, lastByte;

void USART2_IRQHandler(void) {
    unsigned status=USART2->SR, ch=USART2->DR & 255, now=HAL_GetTick();
    unsigned mask=enter_irq(), next=(head+1)%FRAME_SLOTS;
    int end=ch=='\r' || ch=='\n';
    if (status&15) {
        ++rxErrors; rxFlags|=status&15; dirty=1;
    } else if (status&32) {
        if (used && now-lastByte>=FRAME_MS) dirty=1;
        lastByte=now;
        if (!end && !dirty) {
            if (!used) {
                rx[head].generation=epoch;
                rx[head].eligible=ready();
            }
            if (used==FRAME_BYTES-1 || next==tail || ch<32 || ch>126) dirty=1;
            else {
                if (ch>='a' && ch<='z') ch-=32;
                rx[head].text[used++]=(char)ch;
                if (used==1 && (ch=='Q' || ch=='C' || ch=='R')) end=1;
            }
        }
        if (end) {
            if (dirty) { ++drops; events|=EV_BAD; }
            else if (used) {
                rx[head].text[used]=0;
                head=next;
            }
            used=dirty=0;
        }
    }
    __set_PRIMASK(mask);
}

static void uart(const char *s) {
    while (*s && !trip) {
#ifdef JOINT_HOST
        host_tx(*s++);
#else
        while (!(USART2->SR&128)) { if (trip) return; }
        USART2->DR=*s++;
#endif
    }
}

static void hardware(void) {
    PB->OTYPER|=0x3c0;
    PB->BSRR=0x1c0;waitbus();waitbus();PB->BSRR=0x200;
    lastAB=(GPIOA->IDR>>8)&3;
    NVIC_EnableIRQ(EXTI9_5_IRQn);
    HAL_TIM_PWM_Start(&htim3,TIM_CHANNEL_1);
    ADC1->CR2|=1; HAL_Delay(3); ADC1->CR2|=B(30);
}

typedef struct { int x, goal, duty, voltage, state, stop; } Snapshot;
/* Keep the snapshot in caller storage. No aggregate returns or arguments. */
static void snapshot(volatile Snapshot *s) {
    unsigned mask=enter_irq();
    s->x=degrees(raw,&cal); s->goal=target; s->duty=pwm;
    s->voltage=adc; s->state=mode; s->stop=blocked;
    __set_PRIMASK(mask);
}

static const char *state(int current, int stop) {
    return current==SEEK ? "HOME" : current==FAULT ? "FAULT" : current==LOCK ? "LOCK" :
           stop<0 ? "MIN" : stop>0 ? "MAX" : "RUN";
}

static void query(void) {
    char line[100];
    volatile Snapshot s;
    int r, n;
    snapshot(&s);
    r=(s.x%360+360)%360;
    n=sprintf(line,"%s POS %d",state(s.state,s.stop),s.x);
    n+=sprintf(line+n," TURN %d DEG %d",(s.x-r)/360,r);
    n+=sprintf(line+n," SET %d PWM %d",s.goal,s.duty);
    sprintf(line+n," ADC %d\r\n",s.voltage);
    uart(line);
}

static const char *reason(int why) {
    static const char *const names[]={"OK","AB JUMP","SINGLE PHASE?","STALL/WIRE?",
                                     "SEEK TIMEOUT","SEEK LIMIT","BOTH LIMITS","COUNT RANGE","EE GUARD"};
    return names[why];
}

static void diagnostic(void) {
    char line[160];
    unsigned mask=enter_irq(), j=jumps, s=singles, m=missed, e=rxErrors, d=drops, f=rxFlags;
    int why=fault, ok=ready(), low=mode==LOCK;
    int ppr=cal.ppr, trim=cal.trim, n;
    __set_PRIMASK(mask);
    n=sprintf(line,"DIAG %s AB %u",low && !why ? "LOW VOLT" : reason(why),j);
    n+=sprintf(line+n," SINGLE %u MISS? %u",s,m);
    n+=sprintf(line+n," RX %u DROP %u",e,d);
    n+=sprintf(line+n," PPR %d ZERO %d",ppr,trim);
    sprintf(line+n," READY %d SR %u\r\n",ok,f);
    uart(line);
}

static int different(const volatile char *a, const volatile char *b) {
    while (*a && *a==*b) { ++a; ++b; }
    return *a!=*b;
}

static void display(void) {
    static char cache[4][32];
    static unsigned i;
    char line[32];
    volatile Snapshot s;
    int r;
    snapshot(&s);
    r=(s.x%360+360)%360;
    switch (i) {
    case 0: sprintf(line,"POS %d SET %d",s.x,s.goal); break;
    case 1: sprintf(line,"TURN %d DEG %d",(s.x-r)/360,r); break;
    case 2: sprintf(line,"EE %s REC %d",ioerr?"FAIL":valid?"OK":"EMPTY",restored); break;
    default: sprintf(line,"%s ADC %d",state(s.state,s.stop),s.voltage); break;
    }
    if (different(cache[i],line)) { text(i*2,line); strcpy(cache[i],line); }
    i=(i+1)%4;
}

static int erased(const uint8_t *a) {
    unsigned i;
    for (i=0; i<8; ++i) if (a[i]!=255) return 0;
    return 1;
}

/* R never enters BOOT. A concurrent low sample, edge, home or fault cancels
   the install, while SysTick and EXTI continue to supervise the live axis. */
static void load_records(int cold, unsigned generation) {
    uint8_t a[2][8]={{0}}, b[2][8]={{0}};
    Calibration configs[2], selected={DEFAULT_PPR,0};
    int values[2]={0}, status[2], cs, ps, good, badCal, use, ok;
    unsigned mask=enter_irq(), startEdges=edgeCount;
    ok=cold || (generation==epoch && mode==TRACK && !pwm && adc>=TRIP_ADC && !blocked
                && !(~PB->IDR&56) && mag(target-degrees(raw,&cal))<=1);
    __set_PRIMASK(mask);
    if (!ok) { uart("INTERLOCK\r\n"); return; }
    good=readpage(0,a[0]) && !trip && readpage(8,a[1]) && !trip &&
         readpage(16,b[0]) && !trip && readpage(24,b[1]);
    status[0]=unpack_cal(b[0],&configs[0]); status[1]=unpack_cal(b[1],&configs[1]);
    cs=latest(b[0],b[1],status[0],status[1]);
    badCal=cs<0 && !(erased(b[0]) && erased(b[1]));
    if (cs>=0) { selected.ppr=configs[cs].ppr; selected.trim=configs[cs].trim; }
    status[0]=unpack_position(a[0],&selected,&values[0]);
    status[1]=unpack_position(a[1],&selected,&values[1]);
    ps=latest(a[0],a[1],status[0],status[1]);
    use=good && !badCal && ps>=0 && status[ps]==1;
    mask=enter_irq();
    if (!cold && (epoch!=generation || mode!=TRACK || edgeCount!=startEdges || pwm ||
                  blocked || (~PB->IDR&56) || !good)) {
        if (!good && !trip) ioerr=1;
        __set_PRIMASK(mask);
        uart("INTERLOCK\r\n");
        return;
    }
    ioerr=!good || badCal;
    calSlot=cs; calSeq=cs<0 ? 0 : b[cs][1];
    cal.ppr=selected.ppr; cal.trim=selected.trim;
    slot=ps; seq=ps<0 ? 0 : a[ps][1];
    guarded=good && status[0]==3 && status[1]==3;
    valid=restored=use;
    raw=use ? values[ps] : 0;
    blocked=home=0;
    change_mode(use ? TRACK : SEEK);
    stored=degrees(raw,&cal); hold(stored);
    __set_PRIMASK(mask);
    uart(use ? "CRC OK  RESTORED\r\n" : ps>=0 && status[ps]==3 ?
         "MOTION UNSAFE  SEEK HOME K1\r\n" : "NO VALID FRAME  SEEK HOME K1\r\n");
    if (!cold) query();
}

enum { PERIODIC_SAVE, HOME_SAVE, CLEAR_SAVE, LOW_SAVE };
static int save(int kind, unsigned generation) {
    uint8_t a[8];
    int clear=kind==CLEAR_SAVE, next=slot==0 ? 1 : 0, ok, x, count;
    unsigned mask=enter_irq();
    Calibration c;
    c.ppr=cal.ppr; c.trim=cal.trim;
    count=kind==LOW_SAVE ? tripRaw : kind==HOME_SAVE ? 0 : raw;
    x=degrees(count,&c);
    ok=kind==LOW_SAVE || (mode==TRACK && generation==epoch && !trip);
    __set_PRIMASK(mask);
    if (!ok || (kind==PERIODIC_SAVE && (pwm || still<STILL_MS || (!guarded && mag(x-stored)<=5)))) return 0;
    if (!clear && mag(x)>TRAVEL) { ioerr=1; return 0; }
    pack_position(a,count,&c,seq+1,clear);
    mask=enter_irq();
    ok=kind==LOW_SAVE || (!trip && epoch==generation &&
        (kind!=PERIODIC_SAVE || (!pwm && still>=STILL_MS && count==raw)));
    if (ok) guarded=0;
    __set_PRIMASK(mask);
    if (!ok) return 0;
    ioerr=!writepage(next*8,a);
    /* Commit the physical slot even if a trip interrupted the transaction.
       The emergency snapshot then goes to the opposite page at seq+1. */
    if (!ioerr) { slot=next; seq=a[1]; stored=x; valid=!clear; }
    return !ioerr && (kind==LOW_SAVE || epoch==generation);
}

/* Before permitting torque, replace BOTH positions with checked tombstones.
   A torn later write can then only fall back to another request to home. */
static int guard_motion(unsigned generation, int emergency) {
    uint8_t a[8]={0xd1,0,0,0,0,0,0,0};
    int i, next;
    unsigned mask;
    if (guarded) return 1;
    for (i=0; i<2; ++i) {
        if (epoch!=generation || (!emergency && trip)) return 0;
        next=slot==0 ? 1 : 0;
        a[1]=(uint8_t)(seq+1); a[7]=crc(a);
        ioerr=!writepage(8*next,a);
        if (ioerr) {
            mask=enter_irq();
            if (epoch==generation && mode==TRACK) fail(STORAGE);
            __set_PRIMASK(mask);
            return 0;
        }
        slot=next; seq=a[1]; valid=restored=0;
    }
    guarded=1;
    return 1;
}

static void seek_again(void) {
    blocked=home=fault=raw=0;
    valid=restored=0;
    change_mode(SEEK);
    hold(cal.trim);
}

static void calibrate(const Calibration *c, unsigned generation, unsigned eligible) {
    uint8_t page[8];
    unsigned mask=enter_irq();
    int next=calSlot==0 ? 1 : 0;
    int ok=eligible && mode==TRACK && epoch==generation && ready() && !blocked &&
           mag(target-degrees(raw,&cal))<=1;
    __set_PRIMASK(mask);
    if (!ok) { uart("INTERLOCK\r\n"); return; }
    /* Invalidate the previous reference before changing its scale. */
    if (!save(CLEAR_SAVE,generation)) { uart("WRITE FAIL\r\n"); return; }
    pack_cal(page,c,calSeq+1);
    mask=enter_irq();
    ok=epoch==generation && ready() && mode==TRACK && !blocked;
    __set_PRIMASK(mask);
    if (!ok) { uart("INTERLOCK\r\n"); return; }
    ioerr=!writepage(16+next*8,page);
    if (ioerr) { uart("CAL WRITE FAIL\r\n"); return; }
    calSlot=next; calSeq=page[1];
    mask=enter_irq();
    ok=epoch==generation && ready() && mode==TRACK && !blocked;
    if (ok) { cal.ppr=c->ppr; cal.trim=c->trim; seek_again(); }
    else if (mode==TRACK) fail(SEEK_LIMIT);
    __set_PRIMASK(mask);
    uart(ok ? "CAL SAVED SEEK HOME K1\r\n" : "CAL PENDING RESTART\r\n");
}

static void command(const char *s, unsigned generation, unsigned eligible) {
    int t, ok;
    unsigned mask;
    if (!different(s,"Q")) { query(); return; }
    if (!different(s,"D")) { diagnostic(); return; }
    if (!different(s,"U")) {
        mask=enter_irq();
        ok=eligible && epoch==generation && (mode==LOCK || mode==FAULT) && ready();
        __set_PRIMASK(mask);
        if (ok && slot>=0 && !guard_motion(generation,0)) { uart("WRITE FAIL\r\n"); return; }
        mask=enter_irq();
        ok=ok && epoch==generation && ready();
        if (ok) seek_again();
        __set_PRIMASK(mask);
        uart(ok ? "UNLOCK SEEK HOME K1\r\n" : "INTERLOCK\r\n");
        return;
    }
    if (mode!=TRACK || generation!=epoch) { uart("INTERLOCK\r\n"); return; }
    if (!different(s,"R")) { load_records(0,generation); return; }
    if (!different(s,"C")) {
        mask=enter_irq();
        ok=mode==TRACK && epoch==generation;
        if (ok) { hold(degrees(raw,&cal)); restored=0; }
        __set_PRIMASK(mask);
        if (!ok) uart("INTERLOCK\r\n");
        else uart(save(CLEAR_SAVE,generation) ? "CLEARED\r\n" : "WRITE FAIL\r\n");
        return;
    }
    if (*s=='P') {
        Calibration c;
        ++s;
        if (!number(&s,4096,&c.ppr) || *s++!=',' || !number(&s,90,&c.trim) || *s || !permitted(&c))
            uart("CAL RANGE\r\n");
        else calibrate(&c,generation,eligible);
        return;
    }
    if (!number(&s,TRAVEL,&t) || *s) { uart("RANGE -1080 TO 1080\r\n"); return; }
    mask=enter_irq();
    if (mode!=TRACK || generation!=epoch) ok=0;
    else {
        int x=degrees(raw,&cal);
        unsigned pins=~PB->IDR;
        if ((t<x && (blocked<0 || (pins&MIN_PIN))) || (t>x && (blocked>0 || (pins&MAX_PIN)))) ok=-1;
        else {
            if ((blocked<0 && t>x) || (blocked>0 && t<x)) blocked=0;
            target=t; ok=mag(t-x)>1 ? 2 : 1;
            if (ok==2) still=0;
        }
    }
    __set_PRIMASK(mask);
    if (ok==2 && !guard_motion(generation,0)) uart("WRITE FAIL\r\n");
    else if (ok>0) query();
    else uart(ok ? "LIMIT BLOCK\r\n" : "INTERLOCK\r\n");
}

static void service(void) {
    static unsigned tm, refresh;
    unsigned mask=enter_irq(), low=trip, pending=events, generation=epoch;
    int goal=target, why=fault;
    if (low) trip=0;
    else events=0;
    __set_PRIMASK(mask);
    if (low) {
        if (low==1) uart(save(LOW_SAVE,generation) ? "LOW VOLT SAVED\r\n" : "LOW VOLT WRITE FAIL\r\n");
        else if (low==3) uart(guard_motion(generation,1) ? "LOW VOLT SEEK HOME K1\r\n" :
                              "LOW VOLT WRITE FAIL SEEK HOME K1\r\n");
        else uart("LOW VOLT NO ZERO\r\n");
        query();
    } else {
        if ((pending&EV_ZERO) && mode==TRACK && generation==epoch) {
            restored=0;
            uart(save(HOME_SAVE,generation) ? "HOME ZERO SAVED\r\n" : "HOME WRITE FAIL\r\n");
        }
        if ((pending&EV_ARM) && mode==TRACK && generation==epoch) guard_motion(generation,0);
        if (pending&EV_MIN) uart("MIN STOP\r\n");
        if (pending&EV_MAX) uart("MAX STOP\r\n");
        if (pending&EV_FAULT) { uart("FAULT "); uart(reason(why)); uart("\r\n"); }
        if (pending&EV_BAD) uart("FRAME ERROR\r\n");
        if ((pending&KEYS) && !trip) {
            char button[16];
            if (pending&0x4000) command("C",generation,0);
            else {
                sprintf(button,"%d",goal+((pending&4096)?90:-90));
                command(button,generation,0);
            }
        }
    }
    if (trip) return;
    PB->BSRR=B(ioerr || mode==FAULT || mode==LOCK || blocked ? 10 : 26);
    if (head!=tail) {
        char line[FRAME_BYTES];
        unsigned i, gen, eligible;
        mask=enter_irq();
        gen=rx[tail].generation; eligible=rx[tail].eligible;
        for (i=0; i<FRAME_BYTES; ++i) line[i]=rx[tail].text[i];
        tail=(tail+1)%FRAME_SLOTS;
        __set_PRIMASK(mask);
        command(line,gen,eligible);
    }
    if (trip) return;
    if (HAL_GetTick()-tm>=500) { tm=HAL_GetTick(); save(PERIODIC_SAVE,epoch); }
    if (trip) return;
    if (HAL_GetTick()-refresh>=40) { refresh=HAL_GetTick(); display(); }
}

static void joint_run(void) {
    hardware();
    NVIC_EnableIRQ(USART2_IRQn); USART2->CR1|=32;
    panel(); uart("JOINT 9600  Q C R / ANGLE\r\n"); load_records(1,0);
    for (;;) {
        service();
        if (!trip && !events && head==tail) __WFI();
    }
}

#endif
