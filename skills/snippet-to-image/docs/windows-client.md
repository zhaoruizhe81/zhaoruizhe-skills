# Windows 10 和 11 客户端样图

这 37 张图来自[同一份清单](../examples/windows-client.json)。点开图片可查看原始尺寸。机房里的 `PC-101`、用户、地址和日志均为示例数据。与 Windows Server 配套的图见[机房两端对照](architecture-v3.md#35-新增-windows-10-和-11-客户端)。

[系统外观](#系统外观) · [加入域](#加入域) · [地址与域名解析](#地址与域名解析) · [网络盘与权限](#网络盘与权限) · [系统管理](#系统管理) · [任务管理器](#任务管理器)

## 系统外观

![Windows 11 桌面](../examples/win-desktop.png)

| Windows 10 | Windows 11 |
| --- | --- |
| ![开始菜单磁贴](../examples/win10-start.png) | ![居中的开始菜单](../examples/win-start.png) |
| ![文件资源管理器功能区](../examples/win10-files.png) | ![文件资源管理器命令栏](../examples/win-files.png) |
| ![英文控制面板图标视图](../examples/win10-control.png) | ![中文控制面板类别视图](../examples/win-control.png) |
| ![服务标准视图](../examples/win10-services.png) | ![服务扩展视图](../examples/win-services.png) |
| ![任务管理器标签页](../examples/win10-tasks.png) | ![任务管理器侧边栏](../examples/win-tasks.png) |

## 加入域

| 计算机名与域 | 欢迎消息 |
| --- | --- |
| ![加入学校域](../examples/win-join.png) | ![欢迎加入域](../examples/win-welcome.png) |
| **系统属性** | **登录屏幕** |
| ![域成员信息](../examples/win-domain.png) | ![用户登录](../examples/win-login.png) |
| **本地组策略编辑器** | **PowerShell 中的域策略结果** |
| ![本地组策略](../examples/win-policy.png) | ![gpresult 示例回显](../examples/win-powershell.png) |

## 地址与域名解析

| 网络连接 | 以太网状态 |
| --- | --- |
| ![两块网卡](../examples/win-connections.png) | ![连接速度和持续时间](../examples/win-status.png) |
| **自动获取地址** | **租约与 DNS** |
| ![IPv4 属性](../examples/win-dhcp.png) | ![网络连接详细信息](../examples/win-details.png) |
| **第二块网卡的静态地址局部** | **网络设置** |
| ![手动地址](../examples/win-static.png) | ![以太网设置](../examples/win-network.png) |
| **CMD 中的域名解析与映射** | **Edge 中的校园门户** |
| ![nslookup 与 net use 示例回显](../examples/win-cmd.png) | ![校园门户示意页面](../examples/win-edge.png) |

## 网络盘与权限

| 映射网络驱动器 | 此电脑中的 Z 盘 |
| --- | --- |
| ![课程资料共享路径](../examples/win-map.png) | ![已映射的网络驱动器](../examples/win-drives.png) |
| **文件夹共享** | **实验课学生的权限** |
| ![共享属性](../examples/win-share.png) | ![安全权限](../examples/win-security.png) |

## 系统管理

| 系统信息 | 磁盘管理 |
| --- | --- |
| ![设备规格和系统版本](../examples/win-about.png) | ![卷列表和分区图](../examples/win-disks.png) |
| **设备管理器** | **网卡属性** |
| ![设备树](../examples/win-devices.png) | ![网卡制造商与位置](../examples/win-device.png) |
| **注册表编辑器** | **事件查看器** |
| ![文件扩展名选项](../examples/win-registry.png) | ![系统事件与详细消息](../examples/win-events.png) |

## 任务管理器

| CPU 性能 | 启动应用 |
| --- | --- |
| ![CPU 采样曲线](../examples/win-cpu.png) | ![启动应用状态](../examples/win-startup.png) |

在项目根目录运行 `python3 -B scripts/render_snippet.py --batch examples/windows-client.json` 即可重建整组图片。自定义内容可参考[机房快照](../examples/windows-client/school.json)和[视图字段说明](../references/renderer-selection.md#windows-10-和-11)。
