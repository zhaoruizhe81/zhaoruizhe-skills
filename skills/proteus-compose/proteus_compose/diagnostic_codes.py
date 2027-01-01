"""Diagnostic metadata shared by the v1 envelope and the read-only code directory."""


# Recoverable means a missing prerequisite or observation can be supplied without
# changing the design or verdict. It never authorizes repeating an interaction.
_CODES = {}


def _register(category, recoverable, codes, suggestion):
    for code in codes.split():
        if code in _CODES:
            raise ValueError(f'重复诊断码 {code}')
        _CODES[code] = {'category': category, 'recoverable': recoverable, 'suggestion': suggestion}


_register('input', False, 'CLI.ARGUMENT', '按对应命令的 --help 核对必填参数、类型和互斥选项。')
_register('input', False, 'INPUT.INVALID PLAN.INVALID', '按错误位置核对输入格式、取值和引用的文件。')
_register('input', False, 'PROJECT.INVALID', '核对工程格式及完整性，使用完好的工程副本重新检查。')
_register('input', False, 'INDEX.INVALID', '核对器件索引格式和来源库摘要，必要时重新导出索引。')
_register('input', False, 'DEVICE.NOT_FOUND', '用 search 核对器件名称和当前器件库。')
_register('input', False, 'DEVICE.AMBIGUOUS', '核对全部候选的来源库和封装，指定唯一型号。')

_register('environment', True, 'ENVIRONMENT.ERROR', '检查当前阶段的依赖和文件权限，用 doctor 预检对应操作。')
_register('environment', True, 'FILE.MISSING PROJECT.MISSING PLAN.MISSING', '确认输入路径指向可读的原始文件。')
_register('environment', True, 'FIRMWARE.MISSING', '补齐工程引用的同版固件，核对所在目录和文件名。')
_register('environment', True, 'LIBRARY.UNAVAILABLE', '核对器件库路径及 PROTEUS_HOME 下的 DATA/LIBRARY。')
_register('environment', True, 'TEMPLATE.MISSING', '核对默认模板或 PROTEUS_TEMPLATE_PDSPRJ 指向的工程模板。')
_register('environment', True, 'MODEL.MISSING BACKEND.MISSING', '按预检列出的路径和版本补齐后端或模型。')
_register('environment', True, 'DESKTOP.UNAVAILABLE SESSION.BUSY SESSION.ABANDONED',
          '检查交互桌面、依赖和既有窗口，确认桌面空闲后再启动新会话。')
_register('environment', True, 'SESSION.FOREGROUND SESSION.OBSTRUCTED SESSION.DIALOG',
          '核对窗口归属、遮挡和弹窗，保留原始画面并恢复可观测的桌面。')
_register('environment', True, 'OUTPUT.EXISTS', '保留已有结果，指定新的输出路径。')
_register('environment', True, 'OUTPUT.DISK OUTPUT.UNWRITABLE OUTPUT.WRITE',
          '核对剩余空间和写入权限，检查已有产物后选择新路径。')

_register('execution', False, 'SESSION.ERROR SESSION.EXIT SESSION.CANCELLED SESSION.TIMEOUT',
          '保存会话日志和已完成片段，核对退出状态及最后一次操作，避免重复下发。')
_register('execution', False, 'SESSION.OWNERSHIP', '核对进程和窗口归属，停止对归属不明的窗口操作。')
_register('execution', False, 'SESSION.SLOW SESSION.STALLED', '对照仿真时钟和墙钟，检查最后回调及阻塞点。')
_register('execution', False, 'SESSION.SDF', '检查原生网表导出日志及输出文件，核对工程副本。')
_register('execution', False, 'SESSION.ASSERT_TIMEOUT', '核对断言窗口、时钟和事件记录，区分未达条件与记录中断。')

_register('missing_evidence', True, 'EVIDENCE.MISSING ASSERT.INCOMPLETE',
          '保留现有记录，按缺口补齐同次采集的证据，必要时在新目录完整补测。')
_register('missing_evidence', True, 'SESSION.FIRST_FRAME SESSION.STREAM_GAP SESSION.ERC_UNREADABLE',
          '用 session-review 核对首帧、结束标记及原始日志，保留未覆盖区间。')
_register('missing_evidence', False, 'PROJECT.UNSUPPORTED PROJECT.VERSION PROJECT.EXTRA_SHEETS',
          '核对工程版本和图页覆盖范围，对未读取部分另行回读。')
_register('missing_evidence', True, 'PROJECT.POWER_SCRIPT PROJECT.METADATA PROJECT.CDB PROJECT.SHEET '
          'PROJECT.CDB_MISMATCH PROJECT.CONNECTIVITY', '按遗漏项的源文件和偏移核对根图、器件数据库与供电脚本。')

_register('contradiction', False, 'ASSERT.MISMATCH CHECK.OFFLINEFUNCTION',
          '核对首个差异的期望、实测、输入和时刻，再检查固件与断言。')
_register('contradiction', False, 'EVIDENCE.MISMATCH SESSION.MISMATCH FIRMWARE.BINDING',
          '核对输入摘要及会话归属，使用同一次采集的完整原件重新复判。')
_register('contradiction', False, 'MODEL.MISMATCH BACKEND.MISMATCH', '核对预期版本和摘要，切换到匹配的模型或后端。')
_register('contradiction', False, 'INSTRUMENT.MISMATCH CHECK.SDF CHECK.COMPARE CHECK.READBACK',
          '逐项核对工程副本、仪表、位号和网络端点与清单的差异。')
_register('contradiction', False, 'CHECK.ERC HISTORY.NATIVE_ERC', '复核原生 ERC 日志、错误计数和对应工程。')

# ERC rules may also report an undecidable condition or a non-blocking warning.
_register('missing_evidence', False, 'MODEL.UNKNOWN MODULE.MODEL', '核对器件型号，对未覆盖的电气规则另行验证。')
_register('missing_evidence', True, 'NET.CONDITIONAL NET.COVERAGE NET.PIN_TYPE NET.SUPPLY MODEL.UNITS '
          'MCU.INTENT PHASE.RAILS PHASE.TRISTATE', '补齐对应的器件、引脚、供电和驱动条件声明。')
_register('missing_evidence', True, 'LOAD.SOURCE', '核对高电平输出特性、上拉电阻和拉电流限值。')
_register('notice', False, 'KEY.INTERNAL_PULLUP', '核对内部上拉与按键释放电平。')
_register('notice', False, 'LOAD.CHIP LOAD.LED LOAD.PIN LOAD.PORT', '核对电流估算参数、同时工作的负载及额定限值。')
_register('contradiction', False, 'NET.INPUT_DRIVE NET.OUTPUT_CONFLICT NET.OUTPUT_RAIL NET.SUPPLY_LABEL '
          'NET.SUPPLY_SHORT NET.VOLTAGE HIDDEN.BINDING MODEL.SUPPLY MODEL.L293D_SUPPLY',
          '按引脚和网络核对方向、驱动条件、供电及隐藏脚绑定。')
_register('contradiction', False, 'MCU.RST MCU.EA MCU.VCC MCU.GND MCU.CAP_PATH MCU.CAP_VALUE MCU.CLOCK '
          'MCU.CRYSTAL MCU.MODEL MCU.P0_PULLUP MCU.POWER MCU.FIRMWARE MCU.PACKAGE MCU.PROGRAM '
          'STM32.BOOT STM32.CAP_PATH STM32.CLOCK STM32.CRYSTAL STM32.DECOUPLING STM32.IO_5V STM32.ONBOARD '
          'STM32.RESET STM32.SWD STM32.VCAP STM32.VDD_BINDING', '核对主控型号、封装、固件和最小系统接线。')
_register('contradiction', False, 'KEY.BIAS KEY.CONNECTION LED.POLARITY LED.SERIES MODULE.IO MODULE.IO_SHORT',
          '核对模块端点、偏置、极性及负载电流依据。')
_register('contradiction', False, 'MANIFEST.COMPONENT MANIFEST.NET MANIFEST.RESISTANCE SNAPSHOT.NETS '
          'SNAPSHOT.PART SNAPSHOT.VOLTAGE', '对照同版清单和快照，核实器件参数、网络及电压。')
_register('contradiction', False, 'PHASE.CONTENTION PHASE.DOMAIN PHASE.FIRMWARE PHASE.INPUT_DRIVE '
          'PHASE.PORT_CURRENT PHASE.POWER PHASE.PULLUP DYNAMIC.PARALLEL '
          'DYNAMIC.CONTENTION DYNAMIC.POWER DYNAMIC.BIAS DYNAMIC.RELEASE DYNAMIC.LEVEL DYNAMIC.SAMPLES '
          'DYNAMIC.PULLUP DYNAMIC.CAPACITANCE DYNAMIC.RC DYNAMIC.SINK DYNAMIC.TOLERANCE DYNAMIC.RISE '
          'DYNAMIC.SUPPLY DYNAMIC.LIMIT DYNAMIC.DOMAIN', '按工况和时窗核对驱动、供电、实接网络及同次采集的原始记录。')


def catalog(code=None):
    """Return independent, deterministically ordered rows for exact lookup or listing."""
    if code is not None and code not in _CODES:
        raise ValueError(f'未知诊断码 {code}，用 diagnose --codes 查询已登记的诊断码')
    return [dict(code=key, **_CODES[key]) for key in (sorted(_CODES) if code is None else [code])]


def metadata(item, exit_code):
    """Classify individual observations, including mixed reports, without changing their verdict."""
    code = item['code']
    if not isinstance(code, str) or code not in _CODES:
        return {'category': 'unknown', 'recoverable': False, 'suggestion': '保留原诊断和证据，核对生成该报告的工具版本。'}
    fields = _CODES[code].copy()
    if item['severity'] in ('info', 'warning'):
        fields.update(category='notice', recoverable=False)
    elif item['severity'] == 'untested' and fields['category'] in ('contradiction', 'notice'):
        fields.update(category='missing_evidence', recoverable=True)
    elif code == 'ENVIRONMENT.ERROR' and item['stage'] in ('execution', 'offlineExecution', 'nativeExecution'):
        fields.update(category='execution', recoverable=False, suggestion=_CODES['SESSION.ERROR']['suggestion'])
    elif code == 'ASSERT.INCOMPLETE' and exit_code == 2:
        fields = _CODES['ENVIRONMENT.ERROR'].copy()
    elif code == 'SESSION.ASSERT_TIMEOUT' and exit_code == 1:
        fields = _CODES['ASSERT.MISMATCH'].copy()
    return fields
