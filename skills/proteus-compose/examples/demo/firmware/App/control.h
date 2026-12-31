#ifndef DUAL_CONTROL_H
#define DUAL_CONTROL_H

/* One translation unit per node. All time counters are in 1 ms ticks. */
typedef struct {int pos,vel,mode,fault,clamp,alarm,target,offset,flags;} Peer;
typedef struct {int master,pos,home,limit,closed,opened,trip,age,fresh; Peer peer;} Input;
typedef struct {Peer tx;int drive,zero,stop;} Output;

enum { DC_IDLE, DC_JOG, DC_SEEK, DC_WAIT, DC_READY, DC_RUN, DC_LOCK, DC_ACK };
enum { DC_OK, DC_LIMIT, DC_TRIP, DC_LINK, DC_HOME, DC_GRIP, DC_STALL,
       DC_SYNC, DC_TRACK, DC_ABORT };
enum { DC_HOMED=1, DC_CLOSED=2, DC_OPEN=4, DC_FF=8, DC_CROSS=16,
       DC_STILL=32, DC_SLOW=64, DC_RECOVER=128 };
enum { DC_LINK_MS=30, DC_STILL_MS=30, DC_HOME_MS=60000, DC_GRIP_MS=30000,
       DC_JOG_MS=200, DC_STALL_MS=110, DC_SYNC_MS=220, DC_TRACK_MS=180 };

typedef struct { int goal, speed; } DualSegment;
typedef struct {
    int master, mode, fault, connected, still, last, drive, elapsed;
    int history[10], index, velocity;
    int clamp, pending, settings, offset, target, alarm, slow;
    int stalled, deviating, lagging;
    int auto_home, demo, peer_clamp;
    DualSegment path[4];
    int count, segment, reference, speed;
} DualControl;
static DualControl dc;

static int dc_abs(int x) { return x<0 ? -x : x; }
static int dc_bound(int x,int cap) { return x>cap ? cap : x< -cap ? -cap : x; }

void init_control(int master) {
    volatile unsigned char *bytes=(volatile unsigned char *)&dc;
    unsigned i;
    /* Keep reset independent of the ARMCC structure-copy runtime helper. */
    for (i=0;i<sizeof dc;++i) bytes[i]=0;
    dc.master=master;
    dc.settings=DC_FF;
    dc.auto_home=master;
}

static void dc_lock(int reason) {
    if (dc.mode!=DC_LOCK) dc.fault=reason;
    dc.mode=DC_LOCK;
    dc.drive=dc.speed=dc.count=dc.target=dc.pending=0;
    dc.alarm=dc.slow=dc.stalled=dc.deviating=dc.lagging=0;
    dc.auto_home=dc.demo=0;
    /* Leave the clamp energized if a load was present. */
}

static int dc_number(const char **cursor,int *out) {
    const char *p=*cursor;
    int n=0, negative=(*p=='-'), digits=0;
    if (negative) ++p;
    while (*p>='0' && *p<='9') {
        if (++digits>4) return 0;
        n=n*10+(*p++-'0');
    }
    if (!digits) return 0;
    *cursor=p;
    *out=negative ? -n : n;
    return 1;
}

/* No segment becomes executable until the entire line has been checked. */
static int dc_path(const char *p) {
    int i,goal,speed;
    for (i=0;i<4;++i) {
        if (!dc_number(&p,&goal) || dc_abs(goal)>1080 || dc_abs(goal+dc.offset)>1080 ||
            *p++!=',' || !dc_number(&p,&speed) || speed<30 || speed>600) return 0;
        dc.path[i].goal=goal;
        dc.path[i].speed=speed;
        if (!*p) return i+1;
        if (*p++!=';') return 0;
    }
    return 0;
}

static int dc_still(void) { return dc.still>=DC_STILL_MS && !dc.drive; }
static int dc_open(const Input *in) {
    return !dc.clamp && in->opened && !in->closed && !in->peer.clamp &&
           (in->peer.flags&(DC_OPEN|DC_CLOSED))==DC_OPEN;
}
static int dc_gripped(const Input *in) {
    return dc.clamp && in->closed && !in->opened && in->peer.clamp &&
           (in->peer.flags&(DC_OPEN|DC_CLOSED))==DC_CLOSED;
}

static int dc_both_still(const Input *in) {
    return dc_still() && (in->peer.flags&DC_STILL);
}

static void dc_request_grip(int closed) {
    if (dc.clamp!=closed) {
        dc.clamp=closed;
        dc.pending=DC_GRIP_MS;
    }
}

static void dc_start_path(const Input *in,int count) {
    dc.mode=DC_RUN;
    dc.reference=in->pos*1000;
    dc.segment=dc.speed=0;
    dc.count=count;
}

static void dc_command(const Input *in,const char *p) {
    int n, ready=dc.mode==DC_READY && in->peer.mode==DC_READY;
    int stopped=dc_both_still(in);
    char op=*p++;
    if (op=='J' && dc.master && (dc.mode==DC_IDLE || dc.mode==DC_JOG) &&
        (in->peer.mode==DC_IDLE || in->peer.mode==DC_JOG) && dc_open(in) &&
        dc_number(&p,&n) && !*p && dc_abs(n)<=900) {
        if (dc.mode==DC_IDLE) dc.elapsed=0;
        dc.drive=n;
        dc.mode=n ? DC_JOG : DC_IDLE;
    } else if (op=='H' && !*p && dc.master && dc.mode==DC_IDLE) {
        dc.auto_home=1;
    } else if (op=='G' && !*p && dc.master) {
        if (dc.demo) dc.demo=0;
        else if (dc.mode==DC_IDLE || dc.mode==DC_SEEK ||
                 dc.mode==DC_WAIT || dc.mode==DC_READY) {
            dc.demo=1;
            if (dc.mode==DC_IDLE) dc.auto_home=1;
        }
    } else if (stopped && !*p && ((op=='C' && ready) ||
               (op=='O' && (ready || (dc.mode==DC_IDLE && in->peer.mode==DC_IDLE))))) {
        if (op=='O') dc.demo=0;
        dc_request_grip(op=='C');
    } else if (dc.master && (dc.mode==DC_READY || dc.mode==DC_IDLE)) {
        if ((op=='F' || op=='K') && (*p=='0'||*p=='1') && !p[1]) {
            int bit=op=='F' ? DC_FF : DC_CROSS;
            dc.settings=(*p=='1') ? dc.settings|bit : dc.settings&~bit;
        } else if (op=='D' && dc_number(&p,&n) && !*p && dc_abs(n)<=90) {
            dc.offset=n;
        } else if (op=='M' && ready && stopped && dc_gripped(in) &&
                   dc_abs(in->pos+dc.offset)<=1080 && (n=dc_path(p))!=0) {
            dc.demo=0;
            dc_start_path(in,n);
        }
    }
}

/* Reference in millidegrees, speed in degrees/s. At 3 deg/s per tick the
   stopping distance in millidegrees is v*v/6. Never step past an endpoint. */
static void dc_plan(void) {
    DualSegment *part=&dc.path[dc.segment];
    int remaining=part->goal*1000-dc.reference;
    int cap=dc.slow && part->speed>160 ? 160 : part->speed;
    int v=dc_abs(dc.speed);
    if (v*v>=6*dc_abs(remaining) || v>cap) v=v>3 ? v-3 : 0;
    else v=dc_bound(v+3,cap);
    if (v>=dc_abs(remaining)) {
        dc.reference=part->goal*1000;
        dc.speed=0;
    } else {
        dc.speed=remaining<0 ? -v : v;
        dc.reference+=dc.speed;
    }
    dc.target=(dc.reference+(dc.reference<0 ? -500 : 500))/1000;
}

static void dc_motion(const Input *in) {
    const Peer *peer=&in->peer;
    int sync=(dc.master ? peer->pos-in->pos : in->pos-peer->pos)-dc.offset;
    int error, velocity, u, correction;
    if (dc_abs(sync)>38) dc.alarm=1;
    else if (dc_abs(sync)<=22) dc.alarm=0;
    dc.slow=dc.alarm || peer->alarm;
    dc.deviating=dc_abs(sync)>38 ? dc.deviating+1 : 0;
    if (dc.deviating>=DC_SYNC_MS) { dc_lock(DC_SYNC); return; }
    if (dc.master) dc_plan();
    else dc.target=peer->pos+dc.offset;
    error=dc.target-in->pos;
    dc.lagging=dc.master && dc_abs(error)>45 ? dc.lagging+1 : 0;
    if (dc.lagging>=DC_TRACK_MS) { dc_lock(DC_TRACK); return; }

    velocity=dc.master ? dc.speed : (dc.settings&DC_FF) ? peer->vel : 0;
    correction=(dc.settings&DC_CROSS) ? (dc.master ? 10 : -10)*sync : 0;
    u=24*error+(14*velocity-3*dc.velocity)/10+correction;
    if (!velocity && dc_abs(error)<=1 && dc_abs(correction)<=20) u=0;
    dc.drive=dc_bound(u,dc.slow ? 230 : 950);

    /* The master waits for a fresh settled follower before ending each leg. */
    if (dc.master && dc.reference==dc.path[dc.segment].goal*1000 &&
        dc_abs(error)<=1 && dc_abs(sync)<=1 && dc_still() && in->fresh &&
        peer->mode==DC_RUN && (peer->flags&DC_STILL)) {
        if (++dc.segment==dc.count) {
            if (dc.demo) dc.segment=0;
            else dc.mode=DC_READY;
        }
    }
}

static void dc_step(const Input *in,Output *out) {
    const Peer *peer=&in->peer;
    if (!dc.master && in->fresh) {
        dc.settings=peer->flags&(DC_FF|DC_CROSS);
        dc.offset=peer->offset;
        if (dc.mode==DC_IDLE && peer->mode==DC_WAIT && (peer->flags&DC_HOMED)) {
            dc.mode=DC_SEEK;
            dc.elapsed=0;
        } else if (dc.mode==DC_READY && peer->mode==DC_RUN && (peer->flags&DC_HOMED)) {
            dc.mode=DC_RUN;
        } else if (dc.mode==DC_RUN && peer->mode==DC_READY) {
            dc.mode=DC_READY;
            dc.drive=dc.alarm=dc.slow=dc.deviating=0;
        }
    }
    if (dc.mode==DC_SEEK || dc.mode==DC_WAIT || dc.mode==DC_JOG) {
        if (!dc_open(in)) { dc_lock(DC_GRIP); return; }
    }
    if (dc.mode==DC_JOG) {
        if (++dc.elapsed>DC_JOG_MS) { dc.mode=DC_IDLE; dc.drive=0; }
    } else if (dc.mode==DC_SEEK) {
        if (!dc.master && peer->mode!=DC_WAIT) { dc_lock(DC_TRIP); return; }
        if (in->home) {
            int i;
            out->zero=1;
            dc.mode=dc.master ? DC_WAIT : DC_READY;
            dc.last=dc.velocity=dc.still=dc.drive=dc.elapsed=0;
            for (i=0;i<10;++i) dc.history[i]=0;
        } else if (++dc.elapsed>DC_HOME_MS) dc_lock(DC_HOME);
        else dc.drive=-130;
    } else if (dc.mode==DC_WAIT) {
        if (in->fresh && peer->mode==DC_READY && (peer->flags&DC_HOMED)) dc.mode=DC_READY;
        else if (++dc.elapsed>DC_HOME_MS+DC_LINK_MS) dc_lock(DC_HOME);
    } else if (dc.mode==DC_READY || dc.mode==DC_RUN) {
        if (!(peer->flags&DC_HOMED) || (peer->mode!=DC_READY && peer->mode!=DC_RUN &&
            !(dc.mode==DC_READY && !dc.master && peer->mode==DC_WAIT))) {
            dc_lock(DC_TRIP);
        } else if (dc.mode==DC_RUN) {
            if (!dc_gripped(in)) dc_lock(DC_GRIP);
            else dc_motion(in);
        }
    }
}

void control(const Input *in,Output *out,const char *command) {
    const Peer *peer=&in->peer;
    int moved=dc.last!=in->pos, release=0, recover=0;
    int feedback;
    int conflict=in->closed && in->opened;
    int timed=in->age>=DC_LINK_MS;
    int peer_close_request=in->fresh && peer->clamp && !dc.peer_clamp;
    if (in->fresh) dc.peer_clamp=peer->clamp;
    out->zero=0;
    if (in->fresh) dc.connected=1;
    if (timed) dc.connected=0;
    dc.velocity=dc_bound(in->pos-dc.history[dc.index],327)*100;
    dc.history[dc.index]=dc.last=in->pos;
    dc.index=(dc.index+1)%10;
    if (moved || dc.drive) dc.still=0;
    else if (dc.still<DC_STILL_MS) ++dc.still;

    if (in->limit) dc_lock(DC_LIMIT);
    else if (timed) dc_lock(DC_LINK);
    else if (conflict) dc_lock(DC_GRIP);
    else if (command && command[0]=='X' && !command[1]) dc_lock(DC_ABORT);
    else if (dc.mode==DC_LOCK || dc.mode==DC_ACK) {
        /* Each end must explicitly acknowledge. Keep drives inhibited while
           exchanging ACK, then drop both trip lines before returning to idle. */
        recover=!in->home && dc_still() && dc.connected && (dc.clamp ? in->closed : in->opened);
        if (!recover) dc.mode=DC_LOCK;
        else if (peer->flags&DC_RECOVER) {
            if (command && command[0]=='U' && !command[1]) dc.mode=DC_ACK;
        } else if (peer->mode==DC_LOCK) dc.mode=DC_LOCK;
        if (dc.mode==DC_ACK && (peer->mode==DC_ACK || (peer->mode==DC_IDLE && !peer->fault))) {
            release=1;
            if (in->fresh && !in->trip) {
                dc.mode=DC_IDLE;
                dc.fault=dc.offset=0;
                dc.settings=DC_FF;
                recover=0;
            }
        }
    } else if (in->trip || (dc.connected && (peer->mode==DC_LOCK ||
                (peer->mode==DC_ACK ? dc.mode!=DC_IDLE : peer->fault)))) dc_lock(DC_TRIP);
    else if (dc.connected && peer->mode!=DC_ACK) {
        if (command && *command) dc_command(in,command);
        if (!dc.master && peer_close_request && dc.mode==DC_READY &&
            peer->mode==DC_READY && !peer->fault && dc_both_still(in) &&
            !(command && command[0]=='O' && !command[1])) dc_request_grip(1);
        if (dc.auto_home && dc.mode==DC_IDLE && peer->mode==DC_IDLE &&
            dc_open(in) && dc_both_still(in)) {
            dc.auto_home=0;
            dc.mode=DC_SEEK;
            dc.elapsed=0;
        }
        if (dc.demo && dc.mode==DC_READY && peer->mode==DC_READY && dc_both_still(in)) {
            dc_request_grip(1);
            if (dc_gripped(in)) {
                dc.path[0]=(DualSegment){90,240};
                dc.path[1]=(DualSegment){-60,220};
                dc.path[2]=(DualSegment){0,180};
                dc.settings|=DC_FF|DC_CROSS;
                dc_start_path(in,3);
            }
        }
        feedback=dc.clamp ? in->closed : in->opened;
        if (feedback) dc.pending=0;
        if (!feedback && dc.pending && !--dc.pending) dc_lock(DC_GRIP);
        else if (!feedback && dc.clamp && !dc.pending) dc_lock(DC_GRIP);
        else dc_step(in,out);
    }
    if (moved || dc_abs(dc.drive)<100 || dc.mode==DC_SEEK) dc.stalled=0;
    else if (++dc.stalled>=DC_STALL_MS) dc_lock(DC_STALL);

    out->drive=dc.drive;
    out->stop=dc.mode==DC_LOCK || (dc.mode==DC_ACK && !release);
    out->tx.pos=out->zero ? 0 : in->pos;
    out->tx.vel=dc.velocity;
    out->tx.mode=dc.mode;
    out->tx.fault=dc.fault;
    out->tx.target=dc.target;
    out->tx.offset=dc.offset;
    out->tx.clamp=dc.clamp;
    out->tx.alarm=dc.alarm;
    out->tx.flags=dc.settings | (in->closed ? DC_CLOSED : 0) | (in->opened ? DC_OPEN : 0) |
        (dc_still() ? DC_STILL : 0) | (dc.slow ? DC_SLOW : 0) | (recover ? DC_RECOVER : 0) |
        (dc.mode==DC_WAIT || dc.mode==DC_READY || dc.mode==DC_RUN ? DC_HOMED : 0);
}
#endif
