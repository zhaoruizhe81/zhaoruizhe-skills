/* Single-threaded register model. Hooks inject real ISRs at bus boundaries. */
#include <assert.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>

typedef struct { volatile unsigned IDR, BSRR, OTYPER, PR, CCR1, CR1, CR2, DR, SR; } Registers;
static Registers pa, pb, exti, timer, adc1, usart;
#define GPIOA (&pa)
#define GPIOB (&pb)
#define EXTI (&exti)
#define TIM3 (&timer)
#define ADC1 (&adc1)
#define USART2 (&usart)
#define __NOP() ((void)0)
#define __WFI() ((void)0)
#define NVIC_EnableIRQ(n) ((void)0)
#define HAL_TIM_PWM_Start(t,c) ((void)0)
static unsigned ms, primask;
static unsigned HAL_GetTick(void) { return ms; }
static void HAL_Delay(unsigned n) { ms+=n; }
static unsigned __get_PRIMASK(void) { return primask; }
static void __disable_irq(void) { primask=1; }
static void __set_PRIMASK(unsigned x) { primask=x; }

#ifdef CHECK_PRODUCTION
#include "joint.h"
int main(void) { joint_run(); return 0; }
#else
#define JOINT_HOST
#define PB GPIOB
#define B(n) (1u<<(n))
static unsigned waits;
static void waitbus(void) { assert(!primask && pb.BSRR==0x1c0); ++waits; }
static int panel(void) { assert(!primask); return 1; }
static char screen[4][32];
static void text(int row, const char *s) {
    assert(!primask && row>=0 && row<=6 && strlen(s)<32);
    strcpy(screen[row/2],s);
}
static char tx[8192];
static size_t sent;
static void host_tx(char c) {
    assert(!primask && sent+1<sizeof tx);
    tx[sent++]=c; tx[sent]=0;
}
static uint8_t ee[32];
static int reads, writes, wp=-1, badRead=-1, writeAt[32];
static void (*onWrite)(int), (*onRead)(int);
static int readpage(int addr, uint8_t *a) {
    assert(!primask && addr>=0 && addr<=24 && addr%8==0);
    ++reads;
    if (onRead) onRead(addr);
    if (addr==badRead) return 0;
    memcpy(a,ee+addr,8);
    return 1;
}
static int writepage(int addr, uint8_t *a) {
    assert(!primask && addr>=0 && addr<=24 && addr%8==0 && writes<32);
    writeAt[writes++]=addr;
    if (onWrite) onWrite(addr);
    if (addr!=wp) memcpy(ee+addr,a,8);
    return !memcmp(ee+addr,a,8);
}
#include "joint.h"

static void ticks(unsigned n, unsigned pins, unsigned voltage) {
    pb.IDR=~pins; adc1.DR=voltage;
    while (n--) { ++ms; joint_tick(); assert(!primask); }
}
static void ab(unsigned v) {
    pa.IDR=v<<8;
    EXTI9_5_IRQHandler();
    assert(!primask);
}
static void step(int direction) {
    static const unsigned plus[]={1,3,0,2}, minus[]={2,0,3,1};
    ab(direction>0 ? plus[lastAB] : minus[lastAB]);
}
static void byte(unsigned status, unsigned ch) {
    usart.SR=status; usart.DR=ch;
    USART2_IRQHandler();
    assert(!primask);
}
static void feed(const char *s) { while (*s) byte(32,(unsigned char)*s++); }
static void clear_tx(void) { sent=0; tx[0]=0; }
static void send_line(const char *s) { clear_tx(); feed(s); service(); assert(!primask); }
static void has(const char *s) {
    if (!strstr(tx,s)) { fprintf(stderr,"expected [%s] in [%s]\n",s,tx); assert(0); }
}
static void boot_test(void) {
    load_records(1,0);
    assert(mode==SEEK && !pwm && !restored);
    has("NO VALID FRAME  SEEK HOME K1\r\n");
    ticks(10,0,3276);
    assert(pwm==-360);
}
static void home_test(void) {
    clear_tx(); ticks(1,HOME_PIN,3276); service(); ticks(1,0,3276);
    has("HOME ZERO SAVED\r\n");
    assert(mode==TRACK && !pwm && target==cal.trim && valid);
}
static void start_test(void) { boot_test(); home_test(); }

static void expect_status(const char *line, const char *oled) {
    int i;
    send_line("Q");
    assert(!strcmp(tx,line));
    for (i=0; i<4; ++i) display();
    assert(!strcmp(screen[3],oled));
}
static void snapshot_test(void) {
    volatile Snapshot s;
    boot_test();
    expect_status("HOME POS 0 TURN 0 DEG 0 SET 0 PWM -360 ADC 3276\r\n","HOME ADC 3276");
    home_test();
    raw=-13; target=450; drive(125);
    snapshot(&s);
    assert(s.x==-13 && s.goal==450 && s.duty==125 && s.state==TRACK && s.stop==0 && s.voltage==3276);
    expect_status("RUN POS -13 TURN -1 DEG 347 SET 450 PWM 125 ADC 3276\r\n","RUN ADC 3276");
    raw=449; drive(0);
    expect_status("RUN POS 449 TURN 1 DEG 89 SET 450 PWM 0 ADC 3276\r\n","RUN ADC 3276");
    assert(s.x==-13 && s.duty==125);
    ticks(1,MAX_PIN,3127); service();
    expect_status("MAX POS 449 TURN 1 DEG 89 SET 449 PWM 0 ADC 3127\r\n","MAX ADC 3127");
    target=-365; ticks(1,MIN_PIN,3041); service();
    expect_status("MIN POS 449 TURN 1 DEG 89 SET 449 PWM 0 ADC 3041\r\n","MIN ADC 3041");
    ticks(1,0,2); service();
    expect_status("LOCK POS 449 TURN 1 DEG 89 SET 449 PWM 0 ADC 2\r\n","LOCK ADC 2");
    ticks(1,0,3276);
    expect_status("LOCK POS 449 TURN 1 DEG 89 SET 449 PWM 0 ADC 3276\r\n","LOCK ADC 3276");
    send_line("D\r");
    assert(!strcmp(tx,"DIAG LOW VOLT AB 0 SINGLE 0 MISS? 0 RX 0 DROP 0 PPR 90 ZERO 0 READY 0 SR 0\r\n"));
    ticks(250,0,3276); send_line("U\r"); ticks(1,MIN_PIN,2781); service();
    expect_status("FAULT POS 0 TURN 0 DEG 0 SET 0 PWM 0 ADC 2781\r\n","FAULT ADC 2781");
}

static void input_test(void) {
    unsigned i;
    start_test();
    send_line("450\r"); has("RUN POS 0 TURN 0 DEG 0 SET 450 PWM 0 ADC 3276\r\n");
    send_line("-365\n"); assert(target==-365);
    send_line("0\r\n"); assert(!target);
    send_line("-1080\r"); assert(target==-1080);
    send_line("+1080\r"); assert(target==1080);
    send_line("1081\r"); has("RANGE");
    send_line("-1081\r"); has("RANGE");
    send_line("999999999999999\r"); has("RANGE");
    send_line("0000000000000012\r"); has("FRAME ERROR");
    send_line("20C\r"); has("RANGE");
    send_line("13 X\r"); has("RANGE");
    feed("23"); byte(32,0); send_line("4\r"); has("FRAME ERROR");
    feed("5"); ms+=FRAME_MS; send_line("2\r"); has("FRAME ERROR");
    for (i=1; i<=8; i*=2) {
        feed("9"); byte(32|i,'\r'); send_line("C42\r"); has("FRAME ERROR");
    }
    assert(target==1080 && rxErrors==4 && rxFlags==15 && writes==3);
    feed("QQQQQQQ7"); service(); feed("3\r");
    while (head!=tail) service();
    assert(target==1080 && drops==8);
    send_line("d\r"); has("RX 4 DROP 8"); has("SR 15");
    send_line("0\r"); feed("-3"); ticks(20,4096,3276); service();
    assert(target==90);
    send_line("65\r"); assert(target==-365);
    send_line("c"); has("CLEARED"); assert(!valid && !target);
    send_line("r"); has("NO VALID FRAME"); assert(mode==SEEK);
    send_line("R"); has("INTERLOCK");
}

static void recovery_test(void) {
    int n;
    start_test(); send_line("450\r"); ticks(10,0,3276); assert(pwm>0);
    feed("U\r"); ticks(1,HOME_PIN|MIN_PIN,2299);
    assert(mode==LOCK && !pwm && timer.CCR1==1000 && pb.BSRR==0x30000 && trip==3);
    service(); has("LOW VOLT SEEK HOME K1"); has("LOCK POS 0"); has("INTERLOCK");
    n=reads;
    ticks(400,0,2599); send_line("U\r"); has("INTERLOCK");
    ticks(249,0,2600); feed("U\r"); ticks(1,0,2600); service(); assert(mode==LOCK);
    ticks(1,MAX_PIN,3276); ticks(249,0,3276); send_line("U\r"); has("INTERLOCK");
    ticks(1,0,3276); send_line("R"); has("INTERLOCK"); assert(reads==n);
    send_line("450\r"); has("INTERLOCK");
    send_line("C"); has("INTERLOCK");
    send_line("U\r450\r"); has("UNLOCK SEEK HOME K1"); assert(mode==SEEK && !pwm);
    home_test(); has("INTERLOCK"); assert(!target);
    ticks(1,0,2200); service(); ticks(250,0,3276); send_line("U\r");
    ticks(1,MIN_PIN|HOME_PIN,3276); service(); has("FAULT SEEK LIMIT");
    ticks(300,MIN_PIN,3276); send_line("U\r"); has("INTERLOCK");
    ticks(250,0,3276); send_line("R"); assert(mode==FAULT && !pwm);
    send_line("U\r"); assert(mode==SEEK);
    ticks(1,0,2000); service(); has("LOW VOLT NO ZERO"); assert(mode==LOCK);
}

static void motion_test(void) {
    int i;
    start_test();
    send_line("450\r");
    for (i=0; i<449; ++i) { ticks(3,0,3276); step(1); }
    ticks(20,0,3276); send_line("Q"); has("POS 449 TURN 1 DEG 89 SET 450 PWM 0");
    send_line("-365\r");
    for (i=0; i<813; ++i) { ticks(3,0,3276); step(-1); }
    ticks(20,0,3276); send_line("Q"); has("POS -364 TURN -2 DEG 356 SET -365 PWM 0");
    send_line("900\r"); ticks(10,0,3276); ticks(1,MAX_PIN,3276); service(); has("MAX STOP");
    ticks(1,0,3276); send_line("1000\r"); has("LIMIT BLOCK");
    send_line("-900\r"); ticks(10,0,3276); ticks(1,MIN_PIN,3276); service(); has("MIN STOP");
    ticks(1,0,3276); send_line("-1000\r"); has("LIMIT BLOCK");
    ticks(1,MIN_PIN|MAX_PIN,3276); service(); has("FAULT BOTH LIMITS");
    assert(mode==FAULT && !pwm);
}

static void encoder_test(void) {
    int i;
    start_test(); send_line("450\r"); ticks(10,0,3276);
    step(1); ticks(4,0,3276); step(1); ticks(15,0,3276); step(1);
    assert(missed==1 && mode==TRACK && raw==3);
    ab(lastAB^3); service(); has("FAULT AB JUMP");
    assert(raw==3 && !pwm && jumps==1 && missed==2);
    ticks(250,0,3276); send_line("U\r"); has("INTERLOCK");
    for (i=0;i<4;++i) step(1);
    ticks(250,0,3276); send_line("U\r"); assert(mode==SEEK);
    ticks(10,0,3276);
    for (i=0;i<8;++i) ab(lastAB^1);
    service(); has("FAULT SINGLE PHASE?"); assert(mode==FAULT && singles==1 && !pwm);
    for (i=0;i<4;++i) step(-1);
    ticks(250,0,3276); send_line("U\r");
    ticks(810,0,3276); service(); has("FAULT STALL/WIRE?");
    assert(mode==FAULT && !pwm);
    send_line("D\r"); has("AB 1 SINGLE 1 MISS? 2");
    ticks(1,0,2000); service(); has("LOW VOLT NO ZERO");
    ticks(250,0,3276); send_line("U\r"); has("INTERLOCK"); assert(fault==NO_EDGES);
}

static void records_test(void) {
    int x, i, bit, count;
    unsigned p;
    uint8_t a[8], b[8];
    Calibration c={90,0}, out;
    for (x=-1080; x<=1080; ++x) {
        pack_position(a,x,&c,255,0);
        assert(unpack_position(a,&c,&count)==1 && count==x);
        for (bit=0; bit<64; ++bit) {
            a[bit/8]^=1<<(bit%8); assert(!unpack_position(a,&c,&count)); a[bit/8]^=1<<(bit%8);
        }
    }
    for (p=90;p<=4096;++p) {
        c.ppr=p; c.trim=(int)(p%181)-90;
        pack_cal(a,&c,255); pack_cal(b,&c,0);
        assert(unpack_cal(a,&out) && out.ppr==c.ppr && out.trim==c.trim);
        assert(latest(a,b,1,1)==1 && latest(b,a,1,1)==0);
        for (bit=0; bit<64; ++bit) {
            a[bit/8]^=1<<(bit%8); assert(!unpack_cal(a,&out)); a[bit/8]^=1<<(bit%8);
        }
        for (i=-2;i<=2;++i) {
            x=i*4*c.ppr;
            assert(degrees(x,&c)==i*360+c.trim);
            pack_position(a,x-1,&c,1,0); assert(unpack_position(a,&c,&count)==1 && count==x-1);
        }
    }
    c.trim=-90; c.ppr=4096;
    pack_position(a,53248,&c,1,0); assert(unpack_position(a,&c,&count)==1 && count==53248);
    pack_position(a,53300,&c,1,0); assert(!unpack_position(a,&c,&count));
    c.ppr=89; pack_cal(a,&c,0); assert(!unpack_cal(a,&out));
    c.ppr=180; c.trim=91; pack_cal(a,&c,1); assert(!unpack_cal(a,&out));
}

static void calibration_test(void) {
    int i;
    uint8_t legacy[8]={0xa5,7,0xfe,0x64,1,0,0x5a,0xa6};
    memcpy(ee,legacy,8); load_records(1,0);
    assert(restored && raw==-364 && target==-364); has("CRC OK  RESTORED");
    ticks(249,0,3276); send_line("P180,-5\r"); has("INTERLOCK");
    ticks(1,0,3276);
    send_line("P89,0\r"); has("CAL RANGE");
    send_line("P4097,0\r"); has("CAL RANGE");
    send_line("P180,91\r"); has("CAL RANGE");
    send_line("P180,-5x\r"); has("CAL RANGE"); assert(writes==0);
    wp=16; send_line("P180,-5\r"); has("CAL WRITE FAIL"); assert(cal.ppr==90 && calSlot==-1);
    wp=-1; send_line("P180,-5\r"); has("CAL SAVED SEEK HOME K1");
    assert(mode==SEEK && calSlot==0 && ee[16]==0xb1);
    load_records(1,0); assert(mode==SEEK && !valid && cal.ppr==180);
    home_test(); assert(target==-5 && raw==0);
    for (i=0;i<721;++i) step(-1);
    assert(degrees(raw,&cal)==-366);
    hold(degrees(raw,&cal)); ticks(100,0,3276);
    assert(save(PERIODIC_SAVE,epoch)); load_records(1,0);
    assert(restored && raw==-721 && target==-366);
    ticks(250,0,3276); send_line("P360,8\r"); assert(calSlot==1 && cal.trim==8);
    home_test(); ee[31]^=1; load_records(1,0);
    assert(mode==SEEK && !restored && cal.ppr==180 && cal.trim==-5);
    ee[23]^=1; load_records(1,0);
    assert(mode==SEEK && cal.ppr==90 && !cal.trim && ioerr);
}

static void trip_on_bus(int addr) {
    (void)addr;
    onWrite=onRead=NULL;
    step(-1); ticks(1,0,1800); step(-1);
    assert(mode==LOCK && trip && !pwm);
}
static void home_on_bus(int addr) {
    (void)addr; onWrite=NULL;
    ticks(1,HOME_PIN,3276); ticks(1,0,3276);
}
static void concurrency_test(void) {
    int i, n, v;
    Snapshot s;
    start_test();
    primask=1; snapshot(&s); assert(primask && !s.x); primask=0;
    for (i=0;i<12;++i) step(-1);
    hold(-12); ticks(100,0,3276);
    onWrite=home_on_bus;
    assert(!save(PERIODIC_SAVE,epoch)); assert(events&EV_ZERO);
    service(); assert(!stored && !(events&EV_ZERO));
    for (i=0;i<12;++i) step(-1);
    hold(-12); ticks(100,0,3276);
    onWrite=trip_on_bus; n=writes; clear_tx();
    assert(!save(PERIODIC_SAVE,epoch) && trip && raw==-14);
    service(); has("LOW VOLT SEEK HOME K1"); assert(writes==n+3 && !trip && tripRaw==-13);
    assert(writeAt[n]!=writeAt[n+1] && unpack_position(ee+slot*8,&cal,&v)==3);
    ticks(250,0,3276); send_line("U\r"); home_test();
    onRead=trip_on_bus; send_line("R"); assert(trip && mode==LOCK);
    service(); has("LOW VOLT SEEK HOME K1"); assert(tripRaw==-1 && !pwm);
    ticks(250,0,3276); send_line("U\r"); home_test();
    ticks(1,HOME_PIN,3276); onWrite=trip_on_bus; clear_tx(); service();
    assert(!sent && trip && !pwm); service(); has("LOW VOLT SEEK HOME K1");
    assert(!strstr(tx,"HOME ZERO SAVED"));
}

static void during_guard(int addr) {
    (void)addr;
    ticks(20,0,3276);
    assert(!pwm && !guarded);
}
static void trip_on_config(int addr) {
    if (addr==16) { onWrite=NULL; ticks(1,0,1800); }
}
static void interruption_test(void) {
    int i;
    start_test(); ticks(250,0,3276);
    onWrite=trip_on_config; send_line("P180,-5\r");
    assert(mode==LOCK && trip && cal.ppr==90 && !pwm && !sent);
    service(); load_records(1,0);
    assert(cal.ppr==180 && mode==SEEK && !restored);
    home_test(); send_line("450\r");
    for (i=0;i<910;++i) { ticks(2,0,3276); step(1); }
    ticks(120,0,3276); assert(!pwm && still==STILL_MS);
    wp=slot==0 ? 8 : 0;
    ticks(1,0,1800); clear_tx(); service(); has("LOW VOLT WRITE FAIL");
    load_records(1,0); has("MOTION UNSAFE  SEEK HOME K1");
    assert(!restored && mode==SEEK);
}
static void drift_test(void) {
    int i, count, n;
    start_test();
    onWrite=during_guard; send_line("450\r"); onWrite=NULL;
    assert(guarded && !valid && writes==3);
    for (i=0;i<120;++i) { ticks(5,0,3276); step(1); service(); }
    assert(pwm>0 && writes==3);
    for (i=0;i<2;++i) assert(unpack_position(ee+8*i,&cal,&count)==3);
    ticks(1,0,1800); n=writes;
    for (i=0;i<142;++i) step(1);
    service(); has("LOW VOLT SEEK HOME K1");
    assert(raw==262 && writes==n && !pwm && !valid);
    ee[slot*8+7]^=1;
    clear_tx(); load_records(1,0); has("MOTION UNSAFE  SEEK HOME K1");
    assert(mode==SEEK && !restored);
    home_test(); send_line("-450\r");
    ticks(20,0,3276); assert(pwm<0);
    ticks(1,0,1800);
    for (i=0;i<139;++i) step(-1);
    /* Simulate losing power before foreground got any time to save. */
    trip=0; load_records(1,0); assert(mode==SEEK && !restored);
    home_test(); send_line("450\r");
    for (i=0;i<450;++i) { ticks(3,0,3276); step(1); }
    ticks(120,0,3276); assert(!pwm && still==STILL_MS);
    ticks(1,0,1800); clear_tx(); service(); has("LOW VOLT SAVED");
    load_records(1,0); has("CRC OK  RESTORED"); assert(mode==TRACK && restored && raw==450);
    ticks(100,0,3276); wp=slot==0 ? 8 : 0;
    send_line("-450\r"); has("WRITE FAIL"); ticks(50,0,3276);
    assert(mode==FAULT && fault==STORAGE && !pwm);
}

int main(int argc, char **argv) {
    (void)joint_run;
    assert(argc==2);
    memset(ee,255,sizeof ee); pb.IDR=~0u; hardware();
    assert(waits==2 && pb.BSRR==0x200);
    if (!strcmp(argv[1],"input")) input_test();
    else if (!strcmp(argv[1],"snapshot")) snapshot_test();
    else if (!strcmp(argv[1],"recovery")) recovery_test();
    else if (!strcmp(argv[1],"motion")) motion_test();
    else if (!strcmp(argv[1],"encoder")) encoder_test();
    else if (!strcmp(argv[1],"records")) records_test();
    else if (!strcmp(argv[1],"calibration")) calibration_test();
    else if (!strcmp(argv[1],"concurrency")) concurrency_test();
    else if (!strcmp(argv[1],"drift")) drift_test();
    else if (!strcmp(argv[1],"interruption")) interruption_test();
    else return 2;
    printf("%s PASS\n",argv[1]);
    return 0;
}
#endif
