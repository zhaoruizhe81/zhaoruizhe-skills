/* Proteus F401, HSI 16 MHz. Only the controller owns the peer protocol and trips. */
#include "FreeRTOS.h"
#include "task.h"
#include "queue.h"
#include "node.h"

#ifndef DEMO_IO_DELAY
#define DEMO_IO_DELAY 0
#endif

enum { CONTROL_PRIO=2, IO_PRIO=1, DEPTH=4, STACK_WORDS=512, PERIOD=16000 };
static StaticTask_t control_tcb, io_tcb;
static StackType_t control_stack[STACK_WORDS], io_stack[STACK_WORDS];
static TaskHandle_t controller, io;
static QueueHandle_t requests;
static StaticQueue_t queue_tcb;
static uint32_t slots[DEPTH];
static volatile unsigned online, pulses, peak, dropped, jitter, missed;

/* Sampling both sides rejects a wrap during the read. Unsigned differences
   work across both the 32-bit cycle counter and kernel tick rollover. */
static uint32_t cycles(void) {
    uint32_t ms, down;
    do {
        ms=xTaskGetTickCount();
        down=*(volatile uint32_t *)0xe000e018u;
    } while (ms!=xTaskGetTickCount());
    return ms*PERIOD-down;
}

static void control_task(void *unused) {
    TickType_t release;
    uint32_t prev=0;
    (void)unused;
    /* NVIC application IRQs must stay off until after the first SVC. */
    node_init();
    release=xTaskGetTickCount();
    for (;;) {
        uint32_t at, stamp, occupied;
        if (xTaskDelayUntil(&release,1U)==pdFALSE) ++missed;
        at=cycles();
        tick();
        if (pulses) {
            uint32_t dt=at-prev;
            uint32_t error=dt>PERIOD ? dt-PERIOD : PERIOD-dt;
            if (error>jitter) jitter=error;
        }
        prev=at;
        stamp=++pulses;
        if (online) {
            if (xQueueSend(requests,&stamp,0U)!=pdPASS) ++dropped;
            occupied=uxQueueMessagesWaiting(requests);
            if (occupied>peak) peak=occupied;
        }
    }
}

/* Decimal counters, no printf, 64-bit division or wide queue copies. */
static char *field(char *p,char key,unsigned value) {
    static const unsigned places[]={1000000000,100000000,10000000,1000000,
                                    100000,10000,1000,100,10,1};
    unsigned i, started=0;
    *p++=key;
    for (i=0;i<10;++i) {
        char digit='0';
        while (value>=places[i]) { value-=places[i]; ++digit; }
        if (digit!='0' || started || i==9) { *p++=digit; started=1; }
    }
    return p;
}

static int report(unsigned wait) {
    char line[144], *p=line;
    unsigned t,q,d,j,m;
    taskENTER_CRITICAL();
    t=pulses; q=peak; d=dropped; j=jitter; m=missed;
    taskEXIT_CRITICAL();
    *p++='@';
    p=field(p,'R',NODE);
    p=field(p,'P',CONTROL_PRIO);
    p=field(p,'/',IO_PRIO);
    p=field(p,'L',DEMO_IO_DELAY);
    p=field(p,'T',t);
    p=field(p,'Q',q);
    p=field(p,'D',d);
    p=field(p,'J',j);
    p=field(p,'M',m);
    p=field(p,'W',wait);
    p=field(p,'S',uxTaskGetStackHighWaterMark(controller));
    p=field(p,'/',uxTaskGetStackHighWaterMark(io));
    *p++='\r'; *p++='\n'; *p=0;
    return node_console(line);
}

static void io_task(void *unused) {
    uint32_t stamp, next=125, wait=0;
    (void)unused;
    node_banner();
    online=1;
    for (;;) {
        uint32_t age;
        if (xQueueReceive(requests,&stamp,portMAX_DELAY)!=pdPASS) continue;
        age=pulses-stamp;
        if (age>wait) wait=age;
        /* Coalesce stale wakeups, never replay a stale command or display. */
        while (xQueueReceive(requests,&stamp,0U)==pdPASS) { }
        node_foreground();
        if ((int32_t)(pulses-next)>=0 && report(wait)) next=pulses+250;
#if DEMO_IO_DELAY > 0
        vTaskDelay(DEMO_IO_DELAY);
#endif
    }
}

void vApplicationIdleHook(void) { __wfi(); }

void vApplicationGetIdleTaskMemory(StaticTask_t **tcb,StackType_t **stack,
                                   configSTACK_DEPTH_TYPE *words) {
    static StaticTask_t idle_tcb;
    static StackType_t idle_stack[configMINIMAL_STACK_SIZE];
    *tcb=&idle_tcb; *stack=idle_stack; *words=configMINIMAL_STACK_SIZE;
}

void vApplicationStackOverflowHook(TaskHandle_t task,char *name) {
    (void)task; (void)name;
    Trap();
}

int main(void) {
    requests=xQueueCreateStatic(DEPTH,sizeof slots[0],(uint8_t *)slots,&queue_tcb);
    controller=xTaskCreateStatic(control_task,"control",STACK_WORDS,NULL,
                                 CONTROL_PRIO,control_stack,&control_tcb);
    io=xTaskCreateStatic(io_task,"io",STACK_WORDS,NULL,IO_PRIO,io_stack,&io_tcb);
    configASSERT(requests && controller && io);
    vTaskStartScheduler();
    Trap();
    return 1;
}
