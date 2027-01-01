"""The ordered CLI surface. Command implementations own their argument schemas."""

from pathlib import Path


# Names and descriptions are needed for root help and invalid choices, even when
# the corresponding backend cannot be imported on the current machine.
COMMANDS = {
    'search': ('catalog', '按型号检索本地器件库，保留跨库同名项'),
    'device': ('catalog', '精确查询器件的引脚、封装、属性和模型声明'),
    'inspect': ('inspection', '只读工程摘要和解析范围'),
    'extract': ('inspection', '导出工程可读结构，非重建清单'),
    'instrument': ('instrument_cli', '研究、生成原生仪表，复核保存后的完整网表'),
    'trace': ('observations', '从原生截图复判 GPIO、终端字段或示波器 PWM 估读值'),
    'probe': ('probe', '在工程副本监听一次 I²C 事务，或离线复判原生树记录'),
    'wave': ('wave', '在工程副本连续采集 VSM 数字事件，或离线复判并输出 VCD'),
    'run': ('scenario_run', '按仿真时间闭环操作并验收工程，或离线复判'),
    'diagnose': ('diagnostics', '将既有执行报告转为当前结果协议，不重跑实验'),
    'query': ('edit', '按位号、引脚或网络查询相邻端点与供电'),
    'diff': ('edit', '比较两张根图的器件、属性、端点、几何和固件'),
    'edit': ('edit', '在新目录预览或执行受约束的单张根图编辑'),
    'check-project': ('project_erc', '只读检查成品接线、最小系统和分阶段驱动条件'),
    'doctor': ('health', '按操作预检依赖和工程，不启动仿真'),
    'library-index': ('health', '导出指定型号、同名来源及所有封装的只读索引'),
    'session-review': ('health', '逐段复核会话、原始帧与退出记录，不运行桌面'),
    'meters': ('meters', '复读原生仪表位图或按注入回执撤表'),
    'decode': ('decode', '从 wave 目录、PRQ1 或 VCD 解码数字事件并核对时序'),
    'batch': ('batch', '预览、执行或续跑参数实验，逐组核对实际差异'),
    'placement': ('placement', '检查布局约束、局部布线或审计副本'),
    'watch': ('watch', '离线读 CPU 和存储器，或用 Proteus 原生窗口观测断点、寄存器与 SRAM'),
    'analog': ('analog', '在副本记录 SPICE 接受的解算点，导出电压 CSV 与测量结果'),
    'pages': ('pages', '读图页、子图实例和端口，核对展开逻辑 SDF'),
    'case': ('case_cli', '查询、安装和复判可选案例'),
    'timing': ('timing', '从单次采集重算跨信号延迟、保持、禁止窗和先后次序'),
    'fault': ('fault', '在副本上注入单一故障，恢复并核对完整端点和固件'),
    'capabilities': ('capabilities', '按本机、型号、工程及场景查询可用操作和限制'),
    'environment': ('environment', '记录并核对 Python、工具链、器件库、仿真器与依赖版本'),
    'validate': ('cli', '校验清单，默认检查 HEX 和本机库'),
    'compose': ('cli', '生成并严格回读工程'),
    'snapshot': ('cli', '从本机器件库导出快照，无需 HEX、模板、桌面'),
    'check': ('cli', '无库离线 ERC，默认将诊断写入标准输出'),
    'render': ('cli', '从布线场景生成静态 SVG'),
    'simulate': ('cli', '离线执行 8051、STM32F103C8 或 STM32F401 场景，或复判轨迹'),
    'verify': ('cli', '在独立目录用 Proteus 核对已发布的工程和固件'),
    'native': ('cli', '按 Proteus 仿真时钟采集并复判原生窗口'),
}


def desktop_arg(cmd):
    cmd.add_argument('--pds', type=Path, help='PDS.EXE，默认使用 PROTEUS_HOME/BIN/PDS.EXE')


def add_command(sub, name):
    return sub.add_parser(name, help=COMMANDS[name][1])


def register_selected(sub, command, register_builtin, load):
    """Preserve argparse's full choices and order, loading one parser family."""
    selected = COMMANDS[command][0] if command in COMMANDS else None
    for name, (owner, _) in COMMANDS.items():
        if owner != selected:
            add_command(sub, name)
        elif name not in sub.choices:
            if owner == 'cli':
                register_builtin(sub)
            else:
                module = load('.' + owner, __package__)
                module.register(sub)
                sub.choices[command].set_defaults(tool=module)
    if tuple(sub.choices) != tuple(COMMANDS):
        raise RuntimeError(f'命令注册顺序或归属不一致 {selected}')
