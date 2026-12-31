/* Deterministic host bench, never linked into the MCU firmware. */
#include <assert.h>
#include <stdio.h>
#include <string.h>
#include "control.h"

typedef struct {
    DualControl state;
    Input in;
    Output out;
    Peer wire;
    int loss, gain, speed, fraction;
} Axis;
static Axis axes[2];
#define m axes[0]
#define s axes[1]
static int ms;

static void boot(void) {
    int i;
    memset(axes,0,sizeof axes);
    ms=0;
    for (i=0;i<2;i++) {
        init_control(i==0);
        axes[i].state=dc;
        axes[i].in.master=i==0;
        axes[i].in.opened=1;
        axes[i].gain=940;
    }
}

/* Sample both inputs before either controller runs. The wire delivers a
   snapshot two ticks after transmission, with no refresh on dropped frames. */
static void tick(const char *master,const char *slave) {
    int i;
    ++ms;
    for (i=0;i<2;i++) {
        Axis *a=&axes[i], *other=&axes[1-i];
        a->in.trip=other->out.stop;
        a->in.fresh=ms%5==3 && !a->loss;
        if (a->in.fresh) {
            a->in.peer=other->wire;
            a->in.age=0;
        } else ++a->in.age;
    }
    for (i=0;i<2;i++) {
        Axis *a=&axes[i];
        dc=a->state;
        control(&a->in,&a->out,i ? slave : master);
        a->state=dc;
        if (a->out.zero) a->in.pos=0;
        assert(a->out.tx.pos==a->in.pos);
        assert(dc_abs(a->out.drive)<=1000);
        assert(!a->out.stop || !a->out.drive);
        if (ms%5==1) a->wire=a->out.tx;
    }
}

static void wait_ticks(int n) { while (n-->0) tick(NULL,NULL); }

/* A first-order 20 ms test plant with quantized 1 degree feedback. */
static void plant(void) {
    int i;
    for (i=0;i<2;++i) {
        Axis *a=&axes[i];
        a->speed+=(a->out.drive*a->gain-a->speed)/20;
        a->fraction+=a->speed;
        a->in.pos+=a->fraction/1000000;
        a->fraction%=1000000;
    }
    tick(NULL,NULL);
}

static void home(void) {
    wait_ticks(40);
    tick("H",NULL);
    assert(m.out.drive==-130 && !s.out.drive);
    m.in.pos=-4;
    s.in.pos=7;
    wait_ticks(15);
    assert(m.out.drive==-130 && !s.out.drive && !s.out.zero);
    m.in.home=1;
    tick(NULL,NULL);
    assert(m.out.zero && !m.out.drive && m.out.tx.mode==DC_WAIT && !s.out.drive);
    m.in.home=0;
    wait_ticks(10);
    assert(!m.out.zero && !m.out.drive && s.out.drive==-130);
    s.in.home=1;
    tick(NULL,NULL);
    assert(s.out.zero && !s.out.drive);
    s.in.home=0;
    wait_ticks(40);
    assert(s.out.tx.mode==DC_READY && m.out.tx.mode==DC_READY);
    assert(!m.in.pos && !s.in.pos);
}

static void feedback(Axis *a,int closed) {
    a->in.closed=closed;
    a->in.opened=!closed;
}

static void loaded(void) {
    boot(); home();
    tick("C",NULL);
    assert(m.out.tx.clamp && !s.out.tx.clamp);
    feedback(&m,1);
    wait_ticks(10);
    tick("M60,300","C");
    assert(m.out.tx.mode==DC_READY && s.out.tx.clamp);
    wait_ticks(10);
    tick("M60,300",NULL);
    assert(m.out.tx.mode==DC_READY);
    feedback(&s,1);
    wait_ticks(10);
}

static void jog(void) {
    int i;
    boot(); tick("J300","J300");
    assert(!m.out.drive && !s.out.drive && !m.out.stop && !s.out.stop);
    wait_ticks(6);
    tick("J320",NULL);
    assert(m.out.drive==320 && !s.out.drive);
    tick(NULL,"J-560");
    assert(m.out.drive==320 && !s.out.drive);
    for (i=2;i<200;i++) {
        ++m.in.pos;
        tick("J260",NULL);
        assert(m.out.drive==260 && !s.out.drive);
    }
    tick(NULL,NULL);
    assert(!m.out.drive && !s.out.drive && m.out.tx.mode==DC_IDLE);
    boot(); home(); tick("J100","J-100");
    assert(!m.out.drive && !s.out.drive);
}

static void seek(void) {
    int i;
    boot(); while (m.out.tx.mode!=DC_SEEK) {assert(ms<60); wait_ticks(1);}
    for (i=1;i<DC_HOME_MS;i++) {
        tick(NULL,NULL);
        assert(m.out.drive==-130 && !s.out.drive);
    }
    tick(NULL,NULL);
    assert(m.out.stop && m.out.tx.fault==DC_HOME);
    tick("M20,200",NULL);
    assert(s.out.stop && !s.out.drive);
    boot(); wait_ticks(40); tick("H",NULL);
    m.in.home=1;
    wait_ticks(DC_HOME_MS+15);
    assert(s.out.tx.fault==DC_HOME && s.out.stop && m.out.stop);
}

static void commands(void) {
    const char *bad[]={"M","M3","M3,","M0,29","M100,601","M-1081,60","M1081,30",
        "M+2,40","M12,90;","M12,90;-1,0","M10,100;1,50;1,50;1,50;1,50",
        "M999999999999999999999,60","M10,60\r","M2,30X","M20,300,1", "M12,-60",
        "D91","D-91","D12 ","F00","K2","O!","X0","H"};
    unsigned i;
    loaded();
    for (i=0;i<sizeof bad/sizeof *bad;i++) {
        tick(bad[i],"M30,60");
        assert(m.out.tx.mode==DC_READY && !m.out.drive && !s.out.drive && m.out.tx.clamp);
        assert(!m.out.tx.offset && (m.out.tx.flags&(DC_FF|DC_CROSS))==DC_FF);
    }
    tick("D90",NULL); tick("M991,400",NULL);
    assert(m.out.tx.mode==DC_READY);
    tick("M990,600;0,30;-1080,60;5,80",NULL);
    assert(m.out.tx.mode==DC_RUN);
}

static void clamps(void) {
    int closed;
    boot(); home();
    for (closed=1;closed>=0;--closed) {
        const char *cmd=closed ? "C" : "O";
        tick(cmd,cmd);
        wait_ticks(5);
        assert(m.out.tx.clamp==closed && s.out.tx.clamp==closed);
        m.in.opened=m.in.closed=s.in.opened=s.in.closed=0;
        wait_ticks(21000);
        assert(!m.out.stop && !s.out.stop && !m.out.drive && !s.out.drive);
        feedback(&m,closed); feedback(&s,closed);
        wait_ticks(260);
        assert(!m.out.stop && !s.out.stop);
    }
    boot(); home(); tick(NULL,"C");
    wait_ticks(DC_GRIP_MS-2);
    assert(!s.out.stop);
    tick(NULL,"C");
    assert(s.out.stop && s.out.tx.fault==DC_GRIP);
    loaded(); tick("M90,300",NULL); wait_ticks(20);
    tick("O","O");
    assert(m.out.tx.clamp && s.out.tx.clamp);
    s.in.closed=0;
    tick(NULL,NULL);
    assert(s.out.stop && s.out.tx.fault==DC_GRIP && s.out.tx.clamp);
    tick(NULL,NULL);
    assert(m.out.stop && m.out.tx.clamp);
    loaded(); m.in.opened=1;
    tick("M90,300",NULL);
    assert(m.out.stop && m.out.tx.fault==DC_GRIP);
}

static void interlock(void) {
    int i;
    for (i=0;i<2;i++) {
        Axis *a=&axes[i], *other=&axes[1-i];
        loaded(); tick("M90,300",NULL); wait_ticks(40);
        assert(m.out.drive && s.out.tx.mode==DC_RUN);
        a->in.limit=1; tick(NULL,NULL);
        assert(a->out.stop && a->out.tx.fault==DC_LIMIT);
        tick(NULL,NULL);
        assert(other->out.stop && other->out.tx.fault==DC_TRIP);
        wait_ticks(50); tick("U","U"); tick("M90,300","J200");
        assert(a->out.stop && other->out.stop);
        a->in.limit=0;
        wait_ticks(10);
        tick("U","U"); wait_ticks(25);
        assert(m.out.tx.mode==DC_IDLE && s.out.tx.mode==DC_IDLE);
    }
    boot(); wait_ticks(40); tick("J400","X"); tick(NULL,NULL);
    assert(m.out.stop && s.out.stop && s.out.tx.fault==DC_ABORT);
}

static void timeout(void) {
    int mask;
    boot(); m.loss=s.loss=1; wait_ticks(29);
    assert(!m.out.stop && !s.out.stop);
    tick(NULL,NULL);
    assert(m.out.tx.fault==DC_LINK && s.out.tx.fault==DC_LINK);
    for (mask=1;mask<=3;++mask) {
        loaded(); tick("M90,300;-90,300",NULL);
        while (ms%5!=3 || m.in.pos<5) { assert(ms<500); plant(); }
        m.loss=mask&1; s.loss=mask&2;
        wait_ticks(29);
        assert(!m.out.stop && !s.out.stop);
        tick(NULL,NULL);
        if (m.loss) assert(m.out.tx.fault==DC_LINK);
        if (s.loss) assert(s.out.tx.fault==DC_LINK);
        wait_ticks(40); tick("U","U");
        assert(m.out.stop && s.out.stop);
        m.loss=s.loss=0;
        wait_ticks(50); tick("M90,300",NULL);
        assert(m.out.stop && s.out.stop);
        tick("U",NULL); wait_ticks(15);
        assert(m.out.stop && s.out.stop);
        tick(NULL,"U"); wait_ticks(40);
        assert(!m.out.stop && !s.out.stop && !m.out.drive && !s.out.drive);
        tick("M50,300",NULL);
        assert(m.out.tx.mode==DC_IDLE && s.out.tx.mode==DC_IDLE);
        tick("O","O"); feedback(&m,0); feedback(&s,0);
        home();
        assert(!m.out.drive && !s.out.drive);
    }
}

static void faults(void) {
    int i;
    boot(); wait_ticks(7); tick("J200",NULL); wait_ticks(108);
    assert(!m.out.stop);
    tick(NULL,NULL);
    assert(m.out.tx.fault==DC_STALL && !m.out.drive);
    loaded(); tick("M600,400",NULL);
    s.in.pos=38; wait_ticks(10);
    assert(!m.out.tx.alarm && !s.out.tx.alarm);
    s.in.pos=39; wait_ticks(10);
    assert(m.out.tx.alarm && s.out.tx.alarm && (m.out.tx.flags&DC_SLOW));
    assert(dc_abs(s.out.drive)<=230);
    s.in.pos=22; wait_ticks(15);
    assert(!m.out.tx.alarm && !s.out.tx.alarm && !(s.out.tx.flags&DC_SLOW));
    for (i=0;i<230;i++) {
        m.in.pos=m.out.tx.target;
        s.in.pos=m.in.pos+60+i%2;
        tick(NULL,NULL);
        if (m.out.stop || s.out.stop) break;
    }
    assert(i==219 && (m.out.tx.fault==DC_SYNC || s.out.tx.fault==DC_SYNC));
    tick(NULL,NULL); assert(m.out.stop && s.out.stop);
    loaded(); tick("M600,400",NULL);
    for (i=0;i<600 && !m.out.stop;i++) {
        m.in.pos=s.in.pos=i%2;
        tick(NULL,NULL);
    }
    assert(m.out.tx.fault==DC_TRACK);
}

static void demo(void) {
    int i,cycles=0,last_segment=0;
    boot();
    wait_ticks(40);
    tick("G","G");
    wait_ticks(44000);
    assert(m.out.tx.mode==DC_SEEK && !s.out.drive);
    m.in.home=1; wait_ticks(12); m.in.home=0;
    wait_ticks(45000);
    assert(m.out.tx.mode==DC_WAIT && s.out.tx.mode==DC_SEEK);
    s.in.home=1; wait_ticks(45); s.in.home=0;
    assert(m.out.tx.clamp && s.out.tx.clamp);
    wait_ticks(19000);
    feedback(&m,1);
    wait_ticks(1000);
    assert(m.out.tx.mode==DC_READY && s.out.tx.mode==DC_READY);
    feedback(&s,1);
    wait_ticks(10);
    assert(m.out.tx.mode==DC_RUN && s.out.tx.mode==DC_RUN);
    for (i=0;i<10000 && cycles<2;++i) {
        plant();
        assert(!m.out.stop && !s.out.stop);
        if (last_segment==2 && m.state.segment==0) ++cycles;
        last_segment=m.state.segment;
    }
    assert(cycles==2);
    tick("G","G");
    for (i=0;i<5000 && m.out.tx.mode==DC_RUN;++i) plant();
    wait_ticks(40);
    assert(m.out.tx.mode==DC_READY && s.out.tx.mode==DC_READY);
    tick("O","O");
    feedback(&m,0); feedback(&s,0);
    wait_ticks(30);
    assert(!m.out.tx.clamp && !s.out.tx.clamp && !m.out.stop && !s.out.stop);
}

typedef struct { int sum2, peak, count; } Error;
typedef struct {
    Error sync, master, slave, acceleration, cruise, reverse;
    int overshoot;
} Metrics;

static void sample(Error *e,int value) {
    if (dc_abs(value)>e->peak) e->peak=dc_abs(value);
    e->sum2+=value*value;
    ++e->count;
}

static Metrics motion(int ff,int cross,int offset,int load) {
    Metrics score={0};
    int i, sync, last=0, reversal=0, overshoot;
    loaded();
    tick(ff ? "F1" : "F0",NULL); tick(cross ? "K1" : "K0",NULL);
    tick(offset ? "D-12" : "D0",NULL);
    tick("M120,300;-90,300",NULL);
    for (i=0;i<3000 && m.out.tx.mode==DC_RUN;i++) {
        s.gain=load && i>=160 && i<310 ? 313 : 940;
        plant();
        assert(!m.out.stop && !s.out.stop);
        if (i==50) assert(m.out.tx.target>=3 && m.out.tx.target<=5);
        if (i==200) assert(m.out.tx.target>=45 && m.out.tx.target<=46);
        if (m.out.tx.target==120) last=1;
        if (m.out.tx.target<0) { assert(last); reversal=1; }
        sync=s.in.pos-m.in.pos-m.out.tx.offset;
        sample(&score.sync,sync);
        sample(&score.master,m.in.pos-m.out.tx.target);
        sample(&score.slave,s.in.pos-m.out.tx.target-m.out.tx.offset);
        if (i<100) sample(&score.acceleration,sync);
        if (i>=100 && i<400) sample(&score.cruise,sync);
        if (m.state.speed<0 && m.state.speed>-300 && m.out.tx.target>0)
            sample(&score.reverse,sync);
        overshoot=reversal ? -90-s.in.pos+m.out.tx.offset : s.in.pos-m.out.tx.offset-120;
        if (overshoot>score.overshoot) score.overshoot=overshoot;
    }
    assert(i<3000 && reversal && score.cruise.count==300 && score.reverse.count);
    wait_ticks(20);
    assert(m.out.tx.mode==DC_READY && s.out.tx.mode==DC_READY);
    assert(dc_abs(m.in.pos+90)<=1 && dc_abs(s.in.pos-m.in.pos-m.out.tx.offset)<=1);
    assert(!m.out.drive && !s.out.drive);
    tick("O","O");
    assert(!m.out.tx.clamp && !s.out.tx.clamp);
    feedback(&m,0); feedback(&s,0); wait_ticks(260);
    assert(!m.out.stop && !s.out.stop);
    return score;
}

static void improves(Error base,Error adjusted) {
    assert(adjusted.peak<base.peak);
    assert((long long)adjusted.sum2*base.count<(long long)base.sum2*adjusted.count);
}

static void compare(void) {
    Metrics base=motion(0,0,0,0), ff=motion(1,0,0,0);
    Metrics load=motion(1,0,0,1), cross=motion(1,1,0,1);
    improves(base.sync,ff.sync);
    improves(base.cruise,ff.cruise);
    improves(base.acceleration,ff.acceleration);
    improves(base.reverse,ff.reverse);
    improves(load.sync,cross.sync);
    motion(1,1,1,0);
}

static void report(void) {
    int i;
    puts("ff,cross,load,ms,sync_peak,sync_sum2,master_sum2,slave_sum2,acc_peak,cruise_peak,reverse_peak,slave_overshoot");
    for (i=0;i<4;i++) {
        Metrics r=motion(i!=0,i==3,0,i>=2);
        printf("%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d\n",i!=0,i==3,i>=2,
               r.sync.count,r.sync.peak,r.sync.sum2,r.master.sum2,r.slave.sum2,
               r.acceleration.peak,r.cruise.peak,r.reverse.peak,r.overshoot);
    }
}

int main(int argc,char **argv) {
    static const struct { const char *name; void (*run)(void); } cases[]={
        {"jog",jog},{"home",seek},{"commands",commands},{"clamps",clamps},
        {"interlock",interlock},{"timeout",timeout},{"faults",faults},{"motion",compare},{"demo",demo}
    };
    unsigned i;
    if (argc!=2) return 2;
    if (!strcmp(argv[1],"metrics")) { report(); return 0; }
    for (i=0;i<sizeof cases/sizeof *cases;i++) if (!strcmp(argv[1],cases[i].name)) {
        cases[i].run();
        printf("%s PASS\n",argv[1]);
        return 0;
    }
    return 2;
}
