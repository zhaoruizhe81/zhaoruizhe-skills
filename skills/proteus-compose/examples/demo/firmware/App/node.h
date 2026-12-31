#ifndef DUAL_NODE_H
#define DUAL_NODE_H

#include <stddef.h>

#ifndef NODE
#error NODE must be 1 for Master or 2 for Slave
#endif

void node_init(void);
void node_foreground(void);
void node_banner(void);
int node_console(const char *line);
void tick(void);
void encoder(void);
void link_irq(void);
void host_irq(void);

#if NODE == 1
enum { DISPLAY_ROWS=4, DISPLAY_COLS=18 };
void oled_service(unsigned ms, char lines[DISPLAY_ROWS][DISPLAY_COLS+1]);
#endif

#endif
