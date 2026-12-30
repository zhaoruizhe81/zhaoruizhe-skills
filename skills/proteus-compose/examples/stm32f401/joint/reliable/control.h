#ifndef JOINT_CONTROL_H
#define JOINT_CONTROL_H

#include <stdint.h>

#define TRAVEL 1080
#define DEFAULT_PPR 90
#define MAX_RAW 1000000

typedef struct { int integral, last; } PID;
typedef struct { int ppr, trim; } Calibration;

static int clamp(int x, int max) { return x > max ? max : x < -max ? -max : x; }
static int mag(int x) { return x < 0 ? -x : x; }

static int transition(unsigned old, unsigned now) {
    static const signed char step[] = {0,1,-1,0, -1,0,0,1, 1,0,0,-1, 0,-1,1,0};
    return step[(old << 2) | now];
}

/* Keep fractional movement in raw edges. Round the total, never each edge. */
static int degrees(int raw, const volatile Calibration *c) {
    int ppr = c->ppr;
    int d = (mag(raw) * 90 + ppr / 2) / ppr;
    return c->trim + (raw < 0 ? -d : d);
}

static int regulate(PID *p, int target, int pos) {
    int e = target - pos, delta = pos - p->last, u;
    p->last = pos;
    if (mag(e) <= 1) { p->integral = 0; return 0; }
    p->integral = mag(e) < 30 ? clamp(p->integral + e, 600) : 0;
    u = 12*e + p->integral/12 - 52*delta;
    return clamp(u + (mag(e)<18 ? 0 : u>0 ? 240 : u<0 ? -240 : 0), 950);
}

static uint8_t crc(const uint8_t *a) {
    unsigned i, j;
    uint8_t s = 0xff;
    for (i=0; i<7; ++i) {
        s ^= a[i];
        for (j=0; j<8; ++j) s = (uint8_t)((s & 128) ? (s<<1)^7 : s<<1);
    }
    return s;
}

static int permitted(const Calibration *c) {
    return c->ppr >= 90 && c->ppr <= 4096 && c->trim >= -90 && c->trim <= 90;
}

static void pack_cal(uint8_t *a, const Calibration *c, unsigned seq) {
    a[0]=0xb1; a[1]=(uint8_t)seq; a[2]=(uint8_t)c->ppr; a[3]=(uint8_t)(c->ppr>>8);
    a[4]=(uint8_t)c->trim; a[5]=1; a[6]=0; a[7]=crc(a);
}

static int unpack_cal(const uint8_t *a, Calibration *c) {
    Calibration v;
    v.ppr = a[2] + 256*a[3]; v.trim = (int8_t)a[4];
    if (a[0]!=0xb1 || a[5]!=1 || a[6] || crc(a)!=a[7] || !permitted(&v)) return 0;
    c->ppr=v.ppr; c->trim=v.trim;
    return 1;
}

/* Default calibration and clear markers keep the original on-wire format. */
static void encode(uint8_t *a, int x, unsigned seq, int clear) {
    int r = (x%360 + 360)%360;
    a[0]=clear ? 0xc1 : 0xa5; a[1]=(uint8_t)seq; a[2]=(uint8_t)((x-r)/360);
    a[3]=(uint8_t)r; a[4]=(uint8_t)(r>>8); a[5]=0; a[6]=DEFAULT_PPR; a[7]=crc(a);
}

static void pack_position(uint8_t *a, int raw, const Calibration *c, unsigned seq, int clear) {
    if (clear || (c->ppr == DEFAULT_PPR && !c->trim)) {
        encode(a, clear ? 0 : raw, seq, clear);
    } else {
        /* At 4096 PPR even 1170 degrees fits a 16-bit magnitude. */
        a[0]=0xa6; a[1]=(uint8_t)seq; a[2]=(uint8_t)mag(raw); a[3]=(uint8_t)(mag(raw)>>8);
        a[4]=(uint8_t)c->ppr; a[5]=(uint8_t)((c->ppr>>8) | (raw<0 ? 128 : 0));
        a[6]=(uint8_t)c->trim; a[7]=crc(a);
    }
}

/* 0 damaged, 1 usable, 2 cleared/incompatible, 3 motion not yet settled. */
static int unpack_position(const uint8_t *a, const volatile Calibration *active, int *raw) {
    Calibration c = {DEFAULT_PPR, 0};
    int v;
    if (crc(a) != a[7]) return 0;
    if (a[0]==0xd1) return 3;
    if (a[0] == 0xa6) {
        c.ppr = a[4] + 256*(a[5]&127); c.trim = (int8_t)a[6];
        if (!permitted(&c)) return 0;
        v = (a[2]+256*a[3]) * ((a[5]&128) ? -1 : 1);
    } else {
        int r = a[3] + 256*a[4];
        if (r>=360 || a[5] || a[6]!=DEFAULT_PPR) return 0;
        v = (int8_t)a[2]*360 + r;
        if (a[0] == 0xc1) return v == 0 ? 2 : 0;
        if (a[0] != 0xa5) return 0;
    }
    if (mag(degrees(v,&c)) > TRAVEL) return 0;
    if (c.ppr != active->ppr || c.trim != active->trim) return 2;
    *raw = v;
    return 1;
}

static int latest(const uint8_t *a, const uint8_t *b, int sa, int sb) {
    if (sb && (!sa || (uint8_t)(b[1]-a[1]) < 128)) return 1;
    return sa ? 0 : -1;
}

/* The caller checks the delimiter. Reject overflow before multiplication. */
static int number(const char **input, int bound, int *out) {
    const char *s = *input;
    int neg = *s=='-', n=0, digit;
    if (neg || *s=='+') ++s;
    if (*s<'0' || *s>'9') return 0;
    do {
        digit = *s++ - '0';
        if (n > (bound-digit)/10) return 0;
        n = 10*n + digit;
    } while (*s>='0' && *s<='9');
    *input = s; *out = neg ? -n : n;
    return 1;
}

#endif
