# 光猫隐私加固与重启验收指南

针对自有家庭光猫，将配置备份、权限检查、远程上报处理、插件停用、重启验收和恢复组织成一套可以核对的流程。项目附带 Python 标准库工具，默认只读，不包含自动启用 Telnet、刷机或批量猜密码的功能。

实测范围：**天邑 TEWA-7500V，固件 COGI.V1.0.0**。其他型号、地区版本和固件须重新核对对象路径、文件格式与启动逻辑。只关闭网页上的开关不等于完成加固；文件还在固件里也不等于插件正在运行。

## 从哪里开始

1. [先看实测结论与边界](docs/validation.md)。
2. 按[完整操作指南](docs/guide.md)完成备份、权限确认和分层处理。
3. 用[插件及恢复链说明](docs/components.md)判断哪些组件属于处理范围。
4. 按[重启验收清单](docs/reboot-checklist.md)进行配置、文件、进程和联网四层检查。
5. 操作异常时使用[恢复指南](docs/recovery.md)。
6. 发布材料前执行[隐私检查](docs/privacy.md)。

## 工具使用

Python 3.10 或更新版本；运行本项目不需要安装第三方运行依赖。

```sh
python3 -m ont_privacy --help
python3 -m ont_privacy audit --host 192.168.1.1 --username user --output local/before.json
python3 -m ont_privacy backup --host 192.168.1.1 --username '<ADMIN_USERNAME>' --output local/original.dat
python3 -m ont_privacy verify local/after-reboot.json
python3 -m unittest discover -s tests -v
python3 tools/privacy_scan.py
```

密码在终端交互输入，不出现在命令行参数。工具直连本地 RFC1918 IPv4 地址，不使用系统代理；拒绝跨源重定向。审计结果采用字段白名单，不导出密码、Cookie、设备 SN、MAC、UUID、位置或实际 ACS 域名。备份包含敏感信息，写入权限为仅当前用户可读写，并拒绝覆盖已有文件。

`verify` 只检查快照中的配置条件，**不会把“配置正确”升级为“运行时和重启持久性已证明”**。后两项必须按验收清单取得现场证据。读取失败或字段缺失表示未知，不能当成关闭。

## 已验证与未验证

实测完成了两次真实重启，关键上报配置、插件清单和缓存处理保持生效，上网恢复正常。原生 `hgcwmp`、`smart` 容器进程仍存在；本项目不宣称已从固件删除全部远程管理代码。BUCPE 的目标地址在重启后保持本机回环，但这不等于原生模块不再在本地生成统计信息。

没有验证固件升级、恢复出厂、长期平台下发或 OLT/OMCI 管理后的状态。完整原始配置、插件二进制及私有实测日志不在仓库中。

## 项目结构

- `ont_privacy/`：只读审计、配置导出、快照检查。
- `docs/`：按步骤的操作、原理、恢复和脱敏指引。
- `examples/`：人工构造的脱敏示例，不是设备原始导出。
- `tests/`：客户端边界、脱敏和验收逻辑测试。
- `tools/privacy_scan.py`：提交前的隐私格式扫描。

MIT License。请对自己管理或获得授权的设备使用；保留本地恢复入口，逐项改动后回读，避免把不同固件的教程直接批量执行。
