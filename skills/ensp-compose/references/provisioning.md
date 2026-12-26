# 下发与排错：console 驱动、provision、delta、AP/AC

## 1. console 驱动（`driver/console.py`）

先在当前 Shell 设置并导出 `WIN_HOST`（Windows 的局域网 IP）。设备端口从 `.topo` 的 `com_port` 获取。

```bash
printf 'Windows eNSP IP: '
read -r WIN_HOST
export WIN_HOST
```

```python
import os

from ensp_forge.driver.console import ConsoleConfig, ConsoleSession

win_host = os.environ["WIN_HOST"]
console_port = int(input("Device console port from .topo: "))
with ConsoleSession(ConsoleConfig(host=win_host, port=console_port, timeout=25)) as c:
    c.ensure_user_view()
    print(c.run("display ospf peer brief", check=False, timeout=25))
    c.ensure_system_view()
    c.run("sysname BR1-AR1")          # 报错且不是幂等类错误 → CommandFailed(command, output)
    c.save()                          # 自动答 Y/N，处理文件名追问
```

- `ConsoleConfig(host, port, timeout=15, inter_command_delay=0.05)`；`open()` 时吞横幅、拒绝所有 telnet 协商、必要时敲回车催提示符。
- `read_until(pattern, timeout)` 按总时限等待，自动翻页，超时抛 `ConsoleError`。仅启动探测使用 `partial=True` 取部分回显。
- `run()` 保留 `display` 当前视图，其余命令从用户视图自动进入系统视图。`check=True` 逐行检查报错，首行也生效。目标不存在只在 `undo` 时放行。
- `view` 属性：user / system / sub / unknown；`prompt()` 返回最近一次提示符。

## 2. 整批下发

```bash
python3 -m ensp_forge.cli provision out/lab/X.topo --host "$WIN_HOST" --jobs 4
```
- 等价 API：`provision_all(topo_path, cfg_dir, host=, jobs=, save=, dry_run=) -> list[DeviceResult]`；单台 `provision_device(entry, text, host, timeout, save)`。`DeviceResult` 有 `.ok .saved .steps .error .failed_step`。
- `--dry-run` 离线核对配置归属和脚本。正式执行前同样预检全部设备，任何一项错误均不写设备。优先精确同名，忽略标点和大小写后必须唯一。AP 标 `SKIP`。空拓扑、缺配置、空脚本或设备失败退出 5。目录多拓扑、重复端口和无效并发数退出 2。
- 按 `--jobs` 分批并行。运行时失败会等同批任务返回，停止后续批次。按报告核查已修改、失败和未执行三类设备。失败设备可能已执行部分命令，核实当前配置后再补差异。
- `_wait_ready` 最多探测 20 次，每次最多读 3 秒，间隔 1.5 秒。单台设备遇错即停，不同设备可以并行。

### 假成功：下发后必核对
```python
out = c.run("display saved-configuration | include sysname", check=False, timeout=30)
assert any(line.split() == ["sysname", "HQ-Core"] for line in out.splitlines())
```
`saved=True` 要求 save 成功且回读完整的 `sysname` 行。刚启动时 flash 可能为空，等设备就绪后重试。重开工程后再次验收协议和转发，确认配置完整。`--no-save` 跳过保存和回读。

S5700 已引用的 ACL 可能拒绝重发。只有遇到已知的重复规则或绑定报错，且 `display this` 在同一 ACL 或同一接口中找到完整命令时才继续。更改规则需先解除旧绑定，再配置和验证。

## 3. 改配置 = 手写 delta

`provision` 不撤销旧命令。规划改了但设备已配置时，写最小 delta 脚本再下发，同时把改动修回 plan，保证下次全新 build 一致。示例（分店交换机默认路由与 pvid 修正）：
```
system-view
interface Ethernet0/0/1
 undo port trunk pvid vlan
 quit
undo ip route-static 0.0.0.0 0.0.0.0 192.168.199.1
ip route-static 0.0.0.0 0.0.0.0 192.168.199.254
```
下发后 `display saved-configuration | include pvid|route-static` 核对。

## 4. WLAN：AP 上线四步

1. **AP 拿地址**。A1 的 AP 接口使用 Trunk，PVID 为 99，放行 VLAN 50 和 99。总部核心的 Vlanif99 和分店 AR 的 `.99` 子接口分别为当地 AP 分配管理地址。无线终端使用业务 VLAN 50。
2. **AC 两句关键配置**（漏了 AP 永远 `display ap all` 为空、`display capwap configuration` 显示 `Source interface : -`）：
   ```
   wlan
    ap auth-mode no-auth
    capwap source interface vlanif 99
   ```
   对未预先登记的 AP，检查是否落在 `default` 组。A1 已通过 `wlan.aps` 登记五台 AP，先核对已有分组。
3. **划组**（default 组没绑 VAP，AP `nor` 但没 SSID）：
   ```
   wlan
    ap-id 0
     ap-name HQ-AP1
     ap-group kfc
     quit
   ```
   切组会触发 AP reset，短暂 `fault` 后回 `nor`。`ap-id` 按 AP 上线顺序编号，MAC 是 eNSP 分配的（`display ap all` 查），改错名字先改成临时名再换回（`The AP name is already exist`）。
4. **分店 AP 跨三层**。A1 的分店 AR 在管理子接口 `.99` 下发 `dhcp server option 43 sub-option 3 ascii 192.168.99.5`，对应规划的 `option43` 和 AC 管理地址。AP 持有旧租约时，重启该 AP 后确认新租约和注册结果。

验证：`display ap all`（State nor）、`display vap all`（ON / WPA2-PSK / SSID）、`display radio all`。

## 5. AC6005 save busy 的绕过

AC6005 的 `save` 可能返回 `Error: System is busy`，`display saved-configuration` 也可能只有提示符。先保留原包，Ctrl+S 后取回实际工程中的 `<UUID>/vrpcfg.zip`，保留相对路径。给 `forge accept` 追加 `--saved-project 回收目录`，核验当前和下次启动路径、运行设备名、ZIP 唯一条目、配置结尾、SSID、业务 VLAN、AP 组和显式 AP 名单。只记录配置摘要。未指定时仍按控制台回显判定。不要用本地预生成包替代实际保存结果。

```bash
printf 'AC console port from .topo: '
read -r AC_CONSOLE_PORT
CAPTURE_DIR=out/ac-recovery
python3 tools/capture_vrpcfg.py --host "$WIN_HOST" --port "$AC_CONSOLE_PORT" \
    --out "$CAPTURE_DIR/vrpcfg.zip" --cfg "$CAPTURE_DIR/ac.cfg"
```
原包缺失、损坏或仍是旧配置时使用上面的恢复命令。实测 Ctrl+S 后 ZIP 内有完整 AP 名单，但漏掉了新增接口描述。`--saved-project` 也会比对运行和存档的 description 行集合，仍需单独核对本次具体修改及所属接口。脚本清理分页控制符、拒绝截断回显，替换前回读 ZIP 并备份旧包。配置含凭据，留在受控目录。先捕获到独立暂存目录，关闭工程后将修复包放入工程副本，再打开核对修改、AP 和 VAP。再次 Ctrl+S 后重新核对。

## 6. 单台设备无响应

console 连上但 Enter / Ctrl+C 都不回显（VM 卡住）：GUI 点空白取消全选 → 点该设备图标 → Menu → Tools → **Stop Device**（等 12 秒，链路变红）→ **Start Device**。AR 约 2 分钟后才回 `<name>`，期间 OSPF 邻居会经过 ExStart → Full。不要整工程重启：会丢未保存配置，且 11 台 VM 同时启动很慢。

## 7. 收尾顺序（每次改完配置）

1. 设备 `save`（provision 默认做；AC 看 `provision` 结果，busy 则走第 5 节）
2. `display saved-configuration | include sysname` 抽查
3. eNSP 前台 Ctrl+S（`scripts/win/ensp_keys.ps1 -Action save`）
4. 需要交付就打包整个工程目录
