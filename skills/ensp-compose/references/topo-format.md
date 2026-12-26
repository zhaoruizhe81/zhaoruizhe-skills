# eNSP .topo 工程文件格式与保存机制

eNSP 1.3.00.200T 实测。`.topo` 是 UTF-8 文本 XML（声明写的却是 `encoding="UNICODE"`，解析前先替换声明，`driver/topology.py::read_topo` 已处理），CRLF 换行。生成器 `compiler/topo.py::build` → `lib/serializer.py::render`。

## 1. 结构

```xml
<?xml version="1.0" encoding="UNICODE"?>
<topo version="1.2.00.390">
  <devices>
    <dev id="1F9FBA55-CB7D-45FC-99BC-61BC84AE869C" name="HQ-AR1" poe="0" model="AR2240"
         settings="" system_mac="00-E0-FC-9B-50-F1" com_port="2000" bootmode="0"
         cx="380.000000" cy="180.000000" edit_left="407" edit_top="234">
      <slot number="slot17" isMainBoard="1">
        <interface sztype="Ethernet" interfacename="GE" count="3" />
      </slot>
    </dev>
    …
  </devices>
  <lines>
    <line srcDeviceID="…" destDeviceID="…">
      <interfacePair lineName="Copper" srcIndex="1" srcBoundRect_X="…" srcBoundRect_Y="…"
                     tarIndex="…" tarBoundRect_X="…" tarBoundRect_Y="…" … />
    </line>
  </lines>
  <shapes/><txttips/>
</topo>
```

- `id`：设备 UUID，大写。保存的配置就挂在工程目录的 `<UUID>/` 子目录下。`stable_dev_id(namespace, name)` = `uuid5(NAMESPACE_URL, "ensp-forge/{namespace}/{name}")`，同一规划重build不变；`build(..., id_map=)` 可沿用既有工程的 UUID。
- `com_port`：console 端口。**有 console 的设备按 .topo 里的出现顺序从 2000 起编号**（PC/Server/AP 之外的 AR、交换机、AC 都有；PC/Server 为 0）。eNSP 把这些端口监听在 0.0.0.0，mac 可直接 telnet。AP 也有 console 口但没必要用。
- `settings`：设备私有参数字符串，只有 PC / Server / AP 有内容，网络设备为空串。格式见第 3 节。
- `system_mac`：可选（`--system-mac`），不给由 eNSP 分配。
- `interfacename`：`GE` / `Ethernet` / `Serial`；AR2220 的 `GE0/0/0` 与 `GE0/0/1-2` 是两组 slot 行，不能合并（端口名相同但 eNSP 要分行）。
- 链路锚点：src = (x+70.2, y+27)，dst = (x−16.2, y+27)，只影响连线绘制，`media` 为 `Copper`。
- `pos` 坐标同时决定 .topo 的 `cx/cy`、drawio 与 `topo_png` 的位置。

**三个静默失败**（eNSP 打开不报错但行为不对）：`id` 重复、`com_port` 错位、`settings` 格式差一个空格 → 读成默认值。生成器已按实测格式写，手改时对照原文。

## 2. 配置存哪、何时写盘

| 设备 | 载体 | 写盘时机 |
|---|---|---|
| AR 系列 / AC | `<UUID>/vrpcfg.zip`（单条目 `vrpcfg.cfg`） | 设备内 `save` + eNSP **前台 Ctrl+S**。AP 由 AC 管理 |
| 通用 Router | `<UUID>/flash.efz`，1 KiB 数据块 | `build --offline` 预置，Ctrl+S 后重开核验 |
| 交换机 S5700/S3700 | `<UUID>/flash.efz`（`eNSP` 魔数的私有容器） | 设备内 `save` + Ctrl+S。两种机型均支持 [离线生成和更新](zip-probe.md) |
| Server | `<UUID>/PC.xml` | 对话框 Save + Ctrl+S |
| PC | `.topo` 里该设备的 `settings` | 对话框 Apply + Ctrl+S |

- Ctrl+S 必须在 eNSP 窗口前台（`scripts/win/ensp_keys.ps1 -Action save`，内部 SetForegroundWindow + MinimizeAll），等 6 秒再操作文件。
- 打开工程时 eNSP 从这些文件加载配置——所以「打开即已配置」= 交付整个工程目录（`.topo` + 所有 `<UUID>/` 子目录）。
- **AC6005** 的 `save` 有时返回 `System is busy`。Ctrl+S 后检查工程内的实际启动包，文件缺失或损坏时才恢复，见 [持久化](provisioning.md)。
- 要保留已有设备配置，关闭工程并复制整个目录。先用 `forge inspect existing.topo` 对照 UUID，再在副本内运行 `forge patch plan.json existing.topo`。拓扑只替换终端/AP 的 `settings`，Server 按原 UUID 同步修改 `PC.xml` 网卡节点。文件先备份再替换，写入失败时逆序恢复。仅另存拓扑可加 `-o out.topo`，已有文件、符号链接和需要联动的 Server 会中止。
- eNSP 没有「关闭工程」菜单：Menu → File → Exit，弹「是否保存」选 Yes，然后重开 `eNSP_Client.exe` 从 Recent 打开。

## 3. settings 精确格式（`lib/settings.py`，顺序与空格不能动）

PC（首尾各一个空格，字段间**两个空格**）：
```
 -simpc_ip 0.0.0.0  -simpc_mask 0.0.0.0  -simpc_gateway 0.0.0.0  -simpc_mac 54-89-98-03-0F-F6  -simpc_mc_dstip 0.0.0.0  -simpc_mc_dstmac 00-00-00-00-00-00  -simpc_dns1 0.0.0.0  -simpc_dns2 0.0.0.0  -simpc_ipv6 ::  -simpc_prefix 128  -simpc_gatewayv6 ::  -simpc_dhcp_state 0  -simpc_dhcpv6_state 0  -simpc_dns_auto_state 0  -simpc_igmp_version 1  -simpc_group_ip_start 0.0.0.0  -simpc_src_ip_start 0.0.0.0  -simpc_group_num 0  -simpc_group_step 0  -simpc_src_num 0  -simpc_src_step 0  -simpc_type MODE_IS_INCLUDE 
```
- `-simpc_dhcp_state 1` = 开机发 DHCP；eNSP 会把租到的地址回写进 `-simpc_ip/-simpc_mask/-simpc_gateway`（所以 patch 时要保留这三个字段）。
- 静态 IPv6：`-simpc_ipv6 2001:db8:1:a::100  -simpc_prefix 64  -simpc_gatewayv6 2001:db8:1:a::1`。
- MAC 用 `stable_mac(name)`：`54-89-98-` + sha1 前 6 hex。

Server（单空格分隔，无首空格；`2000::2/3000::1` 是 eNSP 出厂默认值）：
```
-domain 0 -eth 54-89-98-8D-52-57 -ipaddr 200.1.2.2 -ipmask 255.255.255.0 -gateway 200.1.2.254 -ipv6addr 2000::2 -ipv6gateway 2000::1 -prefixlen 64 -ipv4dns 0.0.0.0 -ipv6dns 3000::1 -dnslist NULL
```

AP：
```
 -apMac 00-E0-FC-CB-5B-20 -apSN 210235448310296C075B
```
现场 AP 的 MAC 是 eNSP 自动分配的，和 `stable_mac(name, "00-E0-FC")` 不同；AC 的 `ap-id/ap-mac` 用 `auth_mode: no-auth` + 现场划组即可，不要依赖生成器的 MAC 去硬绑。

## 4. 常用操作

```bash
cd scripts/ensp-forge
python3 -m ensp_forge.cli topo plan.json -o out/lab            # 只出 .topo
printf 'Path to the source .topo: '
read -r SOURCE_TOPO
python3 -m ensp_forge.cli patch plan.json "$SOURCE_TOPO" -o patched.topo
python3 tools/pc_ipv6_patch.py in.topo out.topo plan.json      # 只补 PC 的 IPv6 三个字段
```
读端口映射：`read_topo(path)` → `list[TopoEntry(name, model, com_port, dev_id)]`，`com_port>0` 才能下发。
