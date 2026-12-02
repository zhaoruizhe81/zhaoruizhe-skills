"""ensp-forge —— 把一份规划编译成可运行的 eNSP 工程。

    planning.json  →  .topo  +  每设备 VRP 配置  +  vrpcfg.zip 工程包
                   →  .drawio 拓扑图  →  IP/VLAN 规划表 .xlsx

设计原则：规划是唯一的真相，产物全部派生。改一处，全局一致。
"""

__version__ = "0.1.0"

from .lib.models import (  # noqa: F401
    MODELS,
    IfaceGroup,
    ModelSpec,
    check_port,
    get_spec,
    index_of,
    list_models,
    port_of,
    ports_of,
)
