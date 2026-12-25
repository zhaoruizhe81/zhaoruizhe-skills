#include "FreeRTOS.h"
#include "task.h"

#ifndef DEMO_SIMPLE
#define DEMO_SIMPLE 0
#endif

#if !DEMO_SIMPLE
#include "queue.h"
#endif

extern void mark(unsigned pin, unsigned value);
#ifdef DEMO_FP
extern void set_fp(unsigned bits);
extern unsigned read_fp(void);
#endif

enum {
    HIGH_PERIOD = 5,
    LOW_PERIOD = 10,
    BUSY_TICKS = 6,
    TASK_STACK_WORDS = 128
};

static StaticTask_t high_tcb;
static StaticTask_t low_tcb;
static StackType_t high_stack[TASK_STACK_WORDS];
static StackType_t low_stack[TASK_STACK_WORDS];
static volatile TickType_t first_release;
static volatile TickType_t hook_ticks;

#if !DEMO_SIMPLE
static StaticQueue_t queue_control;
#ifdef DEMO_WIDE
#define WORDS 7U
#else
#define WORDS 1U
#endif
static uint8_t queue_storage[WORDS * sizeof(uint32_t)];
static QueueHandle_t demo_queue;
static volatile unsigned low_busy;
#endif

static void high_task(void *argument)
{
    TickType_t release = xTaskGetTickCount();
    unsigned level = 0U;
#if !DEMO_SIMPLE
    unsigned receive_slot = 0U;
    unsigned queue_level = 0U;
    unsigned preempt_level = 0U;
    uint32_t expected = 0U;
#endif

    (void)argument;
    first_release = release;
#ifdef DEMO_FP
    set_fp(0x3f800000U); /* 1 + 1 */
#endif

    for (;;) {
#ifdef DEMO_FP
        if (read_fp() != 0x40000000U) fail(6U);
#endif
        level ^= 1U;
        mark(0U, level);

#if !DEMO_SIMPLE
        /* At the midpoint of each low period, it has already sent a value. */
        if (receive_slot != 0U) {
#ifdef DEMO_WIDE
            uint32_t received[WORDS];
            unsigned i;
#else
            uint32_t received;
#endif

            if (low_busy != 0U) {
                preempt_level ^= 1U;
                mark(4U, preempt_level);
            }
#ifdef DEMO_WIDE
            if (xQueuePeek(demo_queue, received, 0U) != pdPASS) fail(3U);
            for (i = 0; i < WORDS; ++i) {
                if (received[i] != (0x12345678U + 0x1010101U * i + expected)) fail(8U + i);
            }
#else
            if (xQueueReceive(demo_queue, &received, 0U) != pdPASS ||
                received != expected) {
                fail(3U);
            }
#endif
            ++expected;
            queue_level ^= 1U;
            mark(3U, queue_level);
        }
        receive_slot ^= 1U;
#endif

        (void)xTaskDelayUntil(&release, HIGH_PERIOD);
    }
}

static void low_task(void *argument)
{
    /* The high task sets the shared phase before its first delay. */
    TickType_t release = first_release;
    unsigned level = 0U;
#if !DEMO_SIMPLE
    uint32_t sequence = 0U;
    TickType_t busy_start;
#endif

    (void)argument;

#ifdef DEMO_FP
    set_fp(0x40000000U); /* 2 + 2 */
#endif
    for (;;) {
#ifdef DEMO_FP
        if (read_fp() != 0x40800000U) fail(7U);
#endif
        level ^= 1U;
        mark(1U, level);

#if !DEMO_SIMPLE
#ifdef DEMO_WIDE
        {
            uint32_t sent[WORDS];
            unsigned i;
            for (i = 0; i < WORDS; ++i) sent[i] = 0x12345678U + 0x1010101U * i + sequence;
            if (xQueueOverwrite(demo_queue, sent) != pdPASS) fail(4U);
        }
#else
        if (xQueueSend(demo_queue, &sequence, 0U) != pdPASS) {
            fail(4U);
        }
#endif
        ++sequence;

        busy_start = hook_ticks;
        low_busy = 1U;
        while ((TickType_t)(hook_ticks - busy_start) < BUSY_TICKS) {
            /* Volatile reads keep this task runnable until the tick advances. */
        }
        low_busy = 0U;
#endif

#ifdef DEMO_DELAY
        /* Same requested interval, different conversion code on ARMCC5. */
        {
            static volatile unsigned normal = 1U;
#if DEMO_DELAY == 1
            TickType_t period = pdMS_TO_TICKS(normal ? 10U : 50U);
#else
            TickType_t period = normal ? pdMS_TO_TICKS(10U) : pdMS_TO_TICKS(50U);
#endif
            if (period != LOW_PERIOD) fail(15U);
            (void)xTaskDelayUntil(&release, period);
        }
#else
        (void)xTaskDelayUntil(&release, LOW_PERIOD);
#endif
    }
}

void vApplicationTickHook(void)
{
    TickType_t tick = hook_ticks + 1U;

    hook_ticks = tick;
    mark(2U, (unsigned)(tick & 1U));
}

void vApplicationGetIdleTaskMemory(StaticTask_t **tcb, StackType_t **stack,
                                   configSTACK_DEPTH_TYPE *stack_words)
{
    static StaticTask_t idle_tcb;
    static StackType_t idle_stack[configMINIMAL_STACK_SIZE];

    *tcb = &idle_tcb;
    *stack = idle_stack;
    *stack_words = configMINIMAL_STACK_SIZE;
}

void vApplicationStackOverflowHook(TaskHandle_t task, char *task_name)
{
    (void)task;
    (void)task_name;
    fail(2U);
}

void start_demo(void)
{
    TaskHandle_t high;
    TaskHandle_t low;

#if !DEMO_SIMPLE
    demo_queue = xQueueCreateStatic(1U, sizeof(queue_storage), queue_storage,
                                   &queue_control);
    configASSERT(demo_queue != NULL);
#endif

    high = xTaskCreateStatic(high_task, "high", TASK_STACK_WORDS, NULL, 2U,
                             high_stack, &high_tcb);
    low = xTaskCreateStatic(low_task, "low", TASK_STACK_WORDS, NULL, 1U,
                            low_stack, &low_tcb);
    configASSERT(high != NULL);
    configASSERT(low != NULL);

    vTaskStartScheduler();
    fail(5U);
}
