# 下发与排错：console 驱动、provision、delta、AP/AC

## 1. console 驱动（`driver/console.py`）

```python
from ensp_forge.driver.console import ConsoleConfig, ConsoleSession, PROMPT_ANY
with ConsoleSession(ConsoleConfig(host="192.168.1.142", port=2007, timeout=25)) as c:
    c.ensure_user_view()
    print(c.run("display ospf peer brief", check=False, timeout=25))
    c.ensure_system_view()
    c.run("sysname BR1-AR1")          # 报错且不是幂等类错误 → CommandFailed(command, output)
    c.save()                          # 自动答 Y/N，处理文件名追问
```

- `ConsoleConfig(host, port, timeout=15, inter_command_delay=0.05)`；`open()` 时吞横幅、拒绝所有 telnet 协商、必要时敲回车催提示符。
- `read_until(pattern, timeout)` 空闲超时不算错误，返回缓冲并清空；遇 `---- More ----` 自动发空格翻页。
- `run()`：用户视图自动先 `system-view`；`check=True` 时输出含 `ERROR_MARKERS`（`Error:` / `Wrong parameter` / `Unrecognized command` / `Incomplete command` / `Too many parameters` / `Ambiguous command`）且不匹配 `BENIGN`（`already exists` 类幂等报错）就抛 `CommandFailed`。
- `view` 属性：user / system / sub / unknown；`prompt()` 返回最近一次提示符。

## 2. 整批下发

```bash
python3 -m ensp_forge.cli provision out/lab/X.topo --host 192.168.1.142 --jobs 4 [--dry-run] [--no-save]
```
- 等价 API：`provision_all(topo_path, cfg_dir, host=, jobs=, save=, dry_run=) -> list[DeviceResult]`；单台 `provision_device(entry, text, host, timeout, save)`。`DeviceResult` 有 `.ok .saved .steps .error .failed_step`。
- `--dry-run` 只解析脚本不发；退出码 5 = 至少一台失败。单台 fail-fast，多台并行（不同设备可并行，**同一设备不要并行**）。
- `_wait_ready` 启动等待 20 次 × 1.5 秒；设备刚启动时连得上但「假成功」。

### 假成功：下发后必核对
```python
out = c.run("display saved-configuration | include sysname", check=False, timeout=30)
assert "sysname HQ-Core" in out
```
`saved=True` 只代表 `save` 命令没报错。设备启动后 1 分钟内下发，配置可能根本没落地，flash 为空。处理：等 1 分钟，整份 cfg 重发（provision 不 undo，重复下发幂等），再核对。交换机的 `flash.efz` 是私有格式无法离线核对，只能靠这条命令与重开后验证。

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

1. **AP 拿地址**：AP 所在 access VLAN 要有 DHCP 服务器。HQ 让 AC 的业务 VLAN SVI `dhcp select interface`（AC 自己发地址）；分店让分店 AR 的 `.50` 子接口发。
2. **AC 两句关键配置**（漏了 AP 永远 `display ap all` 为空、`display capwap configuration` 显示 `Source interface : -`）：
   ```
   wlan
    ap auth-mode no-auth
    capwap source interface vlanif 50
   ```
   约 45 秒后 AP 自动入线，落在 `default` 组。
3. **划组**（default 组没绑 VAP，AP `nor` 但没 SSID）：
   ```
   wlan
    ap-id 0
     ap-name HQ-AP1
     ap-group kfc
     quit
   ```
   切组会触发 AP reset，短暂 `fault` 后回 `nor`。`ap-id` 按 AP 上线顺序编号，MAC 是 eNSP 分配的（`display ap all` 查），改错名字先改成临时名再换回（`The AP name is already exist`）。
4. **分店 AP 跨三层**：广播 CAPWAP 到不了 AC，分店 AR 子接口加 `dhcp server option 43 sub-option 3 ascii 192.168.50.254`（plan 里 `option43`）。AP 有旧租约时要重启 AP 才会重新 DISCOVER。

验证：`display ap all`（State nor）、`display vap all`（ON / WPA2-PSK / SSID）、`display radio all`。

## 5. AC6005 save busy 的绕过

AP 在线时 AC `save` 一直 `Error: System is busy`，`display saved-configuration` 永远空；Ctrl+S 会把工程目录的 AC `vrpcfg.zip` 写成空配置。

```bash
python3 tools/capture_vrpcfg.py --host 192.168.1.142 --port 2004 \
    --out D:/ensp/a1pack/FC160D45-674F-4ED0-819A-6E69EE631E57/vrpcfg.zip --cfg ac.cfg
```
流程：**先最后一次 Ctrl+S** → 再覆盖 zip → PowerShell 读回 zip 条目确认含 `sysname HQ-AC`、`capwap source interface`、`ap-name`。之后再 Ctrl+S 会再次覆盖，要重做。AP 未入线时 AC 的 `save` 是正常的——要省事就在 AP 上线前先 save 一次基线。

## 6. 单台设备无响应

console 连上但 Enter / Ctrl+C 都不回显（VM 卡住）：GUI 点空白取消全选 → 点该设备图标 → Menu → Tools → **Stop Device**（等 12 秒，链路变红）→ **Start Device**。AR 约 2 分钟后才回 `<name>`，期间 OSPF 邻居会经过 ExStart → Full。不要整工程重启：会丢未保存配置，且 11 台 VM 同时启动很慢。

## 7. 收尾顺序（每次改完配置）

1. 设备 `save`（provision 默认做；AC 看 `provision` 结果，busy 则走第 5 节）
2. `display saved-configuration | include sysname` 抽查
3. eNSP 前台 Ctrl+S（`scripts/win/ensp_keys.ps1 -Action save`）
4. 需要交付就打包整个工程目录
