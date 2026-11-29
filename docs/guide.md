# 完整操作指南

## 0 明确目标与边界

目标是减少自有光猫的远程管理、插件自动加载和配置中的外部上报目标，并用重启验收证明当前版本下的持久性。不是刷除整个固件，也不是阻断运营商网络侧所有记录。不要修改 PON 注册、光学校准、生产序列号、宽带桥接、IPTV 或语音配置。

本指南将“配置开关”“磁盘文件”“实际进程”“真实重启”分别验证。任何一层失败都要记录；不能用操作返回成功代替验收。

## 1 确认拓扑和访问路径

实测拓扑为：电脑 → 自有路由器 PPPoE 拨号 → 桥接光猫 → 运营商网络。光猫桥接不表示它没有独立管理地址或管理业务连接。

1. 从本机路由表确认家庭路由器；从光猫标签确认管理地址和型号。
2. 使用 Clash/Mihomo TUN 时，将光猫管理地址以 `/32` 加入 `tun.route-exclude-address`，保留配置备份并使设置生效。
3. 检查路由表，确认管理流量走物理家庭网络，而不是 TUN。仅有 `DIRECT` 分流规则不一定等同于退出 TUN 路由。
4. 若仍不能访问，在路由器物理 WAN 上建立独立管理接口，例如 `192.168.1.2/24` 对应光猫 `192.168.1.1`。不填默认网关和 DNS，不替换 PPPoE 接口。
5. 按路由器现有网络隔离设计配置必要的转发和源地址转换。不要为了访问光猫把整个 WAN 变成 LAN，或开启公网管理端口。
6. 验证光猫和互联网均可访问，再继续。

地址只是文档示例。不要把光猫管理网段配置到与现有内网冲突的网段。

## 2 先导出原始配置

```sh
python3 -m ont_privacy backup --host 192.168.1.1 --username user --output local/original.dat
```

若普通账号不能导出，应先取得合法管理员权限，再用相同命令导出。实测导出接口是 `GET /hgdumpcfg`；成功下载不是恢复演练，必须检查文件并记录大小、SHA-256，确认没有下载到 HTML 登录页。

额外备份以下文本文件，保持原文件内容、权限与校验文件记录：

- `/usr/local/factory/sysinfo.xml` 及 `_md5`。
- `/config/work/lastgood.xml`、`backup_lastgood.xml` 及其校验文件。
- `/usr/cmcc_app/backup_b_lastgood.xml`。
- `/usr/cmcc_app/preinstall_bundle.json`。
- `/usr/cmcc_app/conf/chinamobile.plugins` 和 `.bak`。
- `/usr/cmcc_app/conf/config.properties`、`start_java.sh`。
- `/config/work/bucpe_inform0.json` 及 `_md5`。
- `/usr/cmcc_app/bck_bucpe_inform0.json` 及 `_md5`。

这些文件可能含全部账号、设备标识和宽带配置，只存放在本机 `local/` 或独立离线备份中，不能提交 Git。保存旧插件原件时不要将其留作运行目录下可再次扫描的 `*.jar`。

## 3 核对超级管理员获取方法

本机实测：普通 `user` 登录后，服务器允许读取包含超级管理员字段的配置对象。该权限问题只在已验证的固件上成立。

认证步骤是 `GET /getChallengeStr` → 计算 `MD5(challenge + ":" + password)` → `GET /lgDevice` 提交 `userName`、`responseChallenge` → 保留会话 Cookie。不要把密码放在命令行或发送到外部网站。出现账号锁定、其他会话占用或权限拒绝就停止，不反复试密码。

下面的片段只对本地设备发起一次普通登录和只读查询；只有最后一行会在本机终端显示返回的管理密码。不要录屏或将终端输出上传到工单。

```python
import getpass
from ont_privacy.client import Client

client = Client("192.168.1.1")
client.login("user", getpass.getpass("Local password: "))
rows = client.json("/getObjs?waitTimeoutMs=5000", [
    {"fullPath": "InternetGatewayDevice.X_HG_FunctionWebLeaf."}
])
account = rows[0]
print("Administrator:", account.get("AdminName", "not returned"))
print("Administrator password:", account.get("AdminPassword", "not returned"))
```

拿到值后，在正常登录入口验证管理员会话，`/getLogStatus` 的 `isAdmin` 应为 true。普通账号和管理员账号名称、密码可能受运营商定制与轮换影响，不提供通用默认超密。

本次没有通过 Telnet 提取超级管理员，也没有运行用户参考的 UNG220Z 工具。权限读取问题本身没有被此加固方案修复；它需要厂商修复服务器鉴权。

## 4 记录当前状态

```sh
python3 -m ont_privacy audit --host 192.168.1.1 --username '<ADMIN_USERNAME>' --output local/before.json
```

检查实际管理业务连接名称及其完整数据模型对象。默认管理对象只适用于本次已验证布局；不匹配时使用 `--management-object` 指定实际对象。脚本中不存在的对象、空响应或缺失字段均应视为未知。

## 5 关闭管理通路和主动上报

以下字段用设备支持的配置 API 修改，再重新读取；不要仅修改前端显示。

| 对象 | 字段 | 目标 |
| --- | --- | --- |
| `InternetGatewayDevice.ManagementServer.` | `PeriodicInformEnable` | false |
| 同上 | `STUNEnable` | false |
| 同上 | `URL` | `http://127.0.0.1:9/disabled` |
| 同上 | `URL1`、`URL2` | 空值或设备接受的本地禁用地址，最终读回确认 |
| 实际专用 TR-069 `WANIPConnection` | `Enable` | false |
| `InternetGatewayDevice.SoftwareModules.ExecEnv.2.` | `Enable` | false，先关闭 OSGi |
| `InternetGatewayDevice.SoftwareModules.ExecEnv.1.` | `Enable` | false，再关闭 JVM |

实测写接口为 `POST /setObjs?waitTimeoutMs=5000`，请求体为包含 `fullPath` 及待修改字段的 JSON 数组。它返回 `[0]` 时仍须回读。某些页面按钮禁用不代表后台一定拒绝写入，但不能据此推断其他型号同样可写。

只关闭专用管理连接。若业务类型是“上网加管理”或“IPTV 加管理”，不得套用上述禁用操作，否则可能断网。ACS 回环处理还要检查是否有独立备用地址、不同协议、其他管理接口。

## 6 临时本地维护与插件停用

需要核对文件和进程时，可在已授权设备上临时开启 LAN Telnet。保持 `TelnetWANEnable=false`，使用设备自己当前的 Telnet 账号；不能假设它与网页密码相同。实测普通维护 Shell 为 uid=1005，后续持久性处理用现有设备凭据验证取得了 root。不要公开任何凭据。

先记录 `id`、`mount`、`ps` 和关键文件，确认目录是否可写。Telnet 是明文协议，维护完成后关闭，并从另一条连接验证端口状态。

对[插件清单](components.md)列出的 11 个包：

1. 建立明确的、可回退的备份目录。
2. 将插件从 `/usr/cmcc_app/` 移出，保留原件，并给备份 JAR 加 `.disabled` 后缀，以免递归 `*.jar` 扫描重新选中。
3. 移走旧 `/usr/cmcc_app/cache/felix-cache`，对备份缓存中的 JAR 同样避免使用可加载的扩展名。
4. 将 `/usr/cmcc_app/preinstall_bundle.json` 置为 `[]`。
5. 将 `conf/chinamobile.plugins` 和 `.bak` 都置为 `<object-stream><list/></object-stream>`；只改其中一个会留下旧自动启动登记。
6. 备份后将可写的 `conf/start_java.sh` 改为只含解释器、说明和 `exit 0` 的脚本。该措施只覆盖使用此文件的路径，固件只读区还可能存在其他启动脚本。
7. 在 `config.properties` 末尾为原有每个 `felix.auto.start.N` 追加空值，并将 `felix.auto.deploy.action` 置空，禁用对应的自动启动和部署。不要删除整个配置文件，文件缺失可能触发默认文件复制。
8. `sync` 后重新检查原加载目录、登记文件、缓存及实际 Java 进程。

本次原生 `smart` 进程仍存在。不要为清掉一个名字而杀死整个 `hi_appm`，它还包含网络、PON、语音等模块。

## 7 处理 BUCPE 和插件平台地址

BUCPE 是独立的原生配置路径，不能把关闭 TR-069 当成关闭它。实测两个 JSON 文件保存了平台、上报、测速、路由跟踪和时间服务地址，另附 MD5 文件。

在备份原件后，对实际存在的两个文件作相同处理：

- `platdomain1`、`platdomain2` 改为 `localhost`。
- `reportpath1/2`、`speedserver1/2` 改为 `http://127.0.0.1:9/disabled`。
- `tracerouteserver`、`plattimeserver` 改为 `127.0.0.1`。
- 保留设备业务配置和计数字段；不要把周期改为未经验证的 0，以免出现紧密循环。
- 对最终文件的实际字节计算 MD5，并以 32 字符十六进制写入对应 `_md5`。先写临时文件、校验，再原子替换。

插件管理平台另保存在原生配置 XML 的 `SWM_GLOBLE_ATTR_CFG_TAB` → `aucJSONAddr`。本次将其改为 `127.0.0.1`，防止保留的插件管理代码继续使用原平台目标。不要从字段名猜测 `ulMode=0` 的含义并盲目写入。

这些措施移除了已识别的外部目标，但不证明嵌入式模块不再产生本地统计数据，也不能覆盖固件中未知的硬编码地址。

## 8 处理启动与配置回退

核对 `/etc/inittab`、`/etc/rc.d/hsan_boot`、`/usr/bin/smart.sh`、`/usr/bin/start_java.sh` 及应用管理配置。实测存在从固件框架区复制默认插件的代码；配置文件缺失是其中一个触发条件。

`sysinfo.xml` 的 `<smart value="0"/>` 在实测中持久存在，但 `hi_cfm get sysinfo.smart` 仍返回 1，因此这个标记单独不构成有效关闭证据。不要把它作为唯一的固化方法。

关掉临时 Telnet 后，确认运行配置里的 `ucTelnetEnable=0`。本次曾发现运行接口显示关闭而磁盘快照仍残留 1，因此对最终主配置及两处回退副本做了同一字段的核对与同步，并更新对应校验文件。

关闭 Telnet 有时会终止已有维护连接。不能假定关掉服务后仍可用原 Shell 完成收尾。本次在服务关闭前准备了一次性、已核对的本地收尾脚本，随后关闭服务，由独立会话完成最后同步与重启；没有注册为开机或周期任务。维护日志只留本地。

本仓库提供离线准备器，**只生成本地候选配置，不上传设备、不重启**：

```sh
python3 tools/prepare_config.py local/current.xml --management-wan '<ACTUAL_TR069_CONNECTION_NAME>' --output local/candidate.xml
```

它只修改已识别的专用管理连接、远程管理、执行环境、管理服务与插件平台字段；同时检查连接名称和本固件实测的独立 TR069 业务选择值，其他值一律拒绝；使用前仍需核对实际模式。候选配置包含原始敏感数据，必须留在本地。生产设备上的落盘方式、内存模型与自动保存时机需要现场确认，不应在运行时盲目覆盖文件。

## 9 重启并验收

进入可接受短暂断网的维护窗口，先确认备份、管理员入口和恢复路径，然后 `sync` 并重启。不能用强制刷写或恢复出厂代替重启。

按[完整验收表](reboot-checklist.md)确认真实 uptime 重置，随后验证管理通路、外部目标、插件文件、实际进程、端口和互联网。至少越过配置中已识别的插件检查周期再复查一次；长时间及升级后的行为另行记录。

## 10 保存结果并脱敏发布

```sh
python3 -m ont_privacy audit --username '<ADMIN_USERNAME>' --output local/after-reboot.json
python3 -m ont_privacy verify local/after-reboot.json
python3 tools/privacy_scan.py
```

公开结果只保留必要产品型号、固件、布尔状态和明确边界。原始备份、Cookie、原始 Shell 输出、照片、抓包和完整 XML 不随指南公开。
