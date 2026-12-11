# Jarvis 聊天部署（虚拟机内，先验证能用）

用户决定（2026-11-22）：开发完了之后先在虚拟机里部署、验证能用；聊天窗口单独开一个应用，在里面尝试聊天；每一次代码版本更新都同步到 GitHub，以防虚拟机更换/丢失。

## 组成

- `server.py`：Jarvis 聊天服务。把 `jarvis-s2-2` 的 Router（live 模式）包成 HTTP 接口，只用标准库 + PyYAML。聊天只走本地 Ollama（logical=local），不回落云端。
- 聊天窗口：单独的应用（Space），调本服务的 `/chat`。

## 诚实原则

- 只返回真实模型的回复。若回落到 Stub 或降级，一律报 503，不拿假回复冒充。
- Key 只从环境变量读（`GEMINI_API_KEY`），绝不写进代码、配置或日志。
- 成本 $0：Ollama 本地免费；Gemini 未接（本服务只走 local）。

## 启动（虚拟机内）

```bash
# 1. 装 Ollama（若虚拟机更换后丢失，须重装；装之前须先有 zstd）
sudo apt-get update && sudo apt-get install -y zstd
curl -fsSL https://ollama.com/install.sh | sh
ollama pull qwen2.5:0.5b
ollama list   # 确认模型在

# 2. 起聊天服务（后台跑，监听 127.0.0.1:8000）
cd ~/workspace/Jarvis/04_源代码/jarvis-chat
nohup python3 server.py > server.log 2>&1 &
curl -s localhost:8000/health
curl -s -X POST localhost:8000/chat -H 'Content-Type: application/json' \
  -d '{"message": "你好"}'
```

## 已知限制

- 虚拟机更换后重起 Ollama 注意代理：新虚拟机里 Ollama systemd 服务默认没有代理环境变量，`ollama pull` 会报 `tls: first record does not look like a TLS handshake`（2026-11-22 第四次换机后实测）。须先给服务加代理 drop-in 再拉模型：
  ```bash
  sudo mkdir -p /etc/systemd/system/ollama.service.d
  printf '[Service]\nEnvironment="HTTP_PROXY=http://hatch-egress-proxy:3128"\nEnvironment="HTTPS_PROXY=http://hatch-egress-proxy:3128"\nEnvironment="NO_PROXY=localhost,127.0.0.1,::1"\nEnvironment="SSL_CERT_FILE=/run/hatch/egress-tls/ca-bundle.pem"\n' | sudo tee /etc/systemd/system/ollama.service.d/proxy.conf
  sudo systemctl daemon-reload && sudo systemctl restart ollama
  ```
  （代理地址取自本机 `/etc/environment`，无凭证版；drop-in 在 `/etc` 下，换机后会丢，重起时须重建。）

- 模型（2026-11-24 用户决定换成 7b）：默认聊天模型是 qwen2.5:7b（原 0.5b 小模型，S2-1/S2-2 验证用的那个，JIS-016 已判它拆分目标不可用；7b 在 S2-6 严格 7/10 达线）。换模型只改 `../jarvis-s2-2/config.yaml` 里 `providers.ollama-local.model` 一行，重启聊天服务即生效，业务代码不动；再想换别的本地模型（Llama/DeepSeek/Mistral）同理，先 `ollama pull` 再改这一行。注意 7b 在本机纯 CPU 上很慢（一句自我介绍约 75 秒），0.5b 约 2–6 秒。Gemini 免费层仍可作云端备选（RPD 20/天，需从 AI Studio 取 Key）。
- 服务是后台进程，虚拟机更换后会停，须按上面第 2 步重起；代码在 GitHub（dache）有备份，重起只须重装 Ollama + 拉模型 + 起服务，不用重写代码。
- 持久化（systemd 服务、开机自启）待后续做。

## 验证记录（2026-11-22）

- Ollama 0.40.17 已装；`ollama serve` 在跑；qwen2.5:0.5b 已拉（397MB）。
- `/health`：ollama_local ok=true、reachable、model_present=true。
- `/chat` 实测（curl）：“你好，你是谁？”→ 模型回“我是阿里云的Qwen模型，我叫通义千问……”（model=ollama-local，tokens 34/56，耗时 7.1s，$0）。
- 聊天应用「Jarvis 聊天」端到端实测（sendmessage 动作）：“你好，请用一句话介绍你自己”→“我是来自阿里云的超大规模语言模型，我叫通义千问。”（status=ok，model=ollama-local，耗时 1.1s）。
- 结论：虚拟机内部署已验证能用。模型是 0.5b 小模型，回复简单；想聊得好需换更大模型或接 Gemini。

## 再次换机重起补充（2026-11-22 第五次换机实测）

- apt 源里 `mirror.cogentco.com` 又慢又卡（单条索引能拖 2 分钟），update 会卡 15 分钟以上；azure 镜像本身 10 秒就完。处理：从 `/etc/apt/sources.list.d/ubuntu.sources` 的 URIs 行里删掉 cogentco 那一项（已备份 `ubuntu.sources.bak-cogentco`），只留 azure，update + 装 zstd 全程约 15 秒。
- Ollama 官方 install.sh 是流式下载（`curl …tar.zst | zstd -d | tar`），走 ollama.com 经代理只有约 95 kB/s，1.5GB 要 100 分钟以上；中途杀掉会留半截解压（`/usr/local/bin/ollama`、`/usr/local/lib/ollama`），须先删干净再重装。
- 快路：直接从 GitHub Releases 下同一文件（`https://github.com/ollama/ollama/releases/download/v0.40.17/ollama-linux-amd64.tar.zst`，实测约 950 kB/s–2.7 MB/s），用发布页 `sha256sum.txt` 验（期望值 `1df9d6228bac5a22e420b242708c0d10e5b886db97bab99d446a41760f4e79af`），再按 install.sh 的步骤手工装（建目录、解压到 /usr/local、建 ollama 用户、写 systemd 服务 + 代理 drop-in）。注意：`/tmp` 只有 512MB tmpfs，1.5GB 的包不要下到 /tmp，下到家目录。
- 模型目录分裂：systemd 服务以 ollama 用户跑，模型目录是 `/usr/share/ollama/.ollama/models`；家目录 `~/.ollama/models` 里的权重服务看不到，`ollama list` 会是空的。处理：把家目录模型文件拷过去再 `chown -R ollama:ollama`（380MB，无需重新 pull），再 `systemctl restart ollama`，`ollama list` 见到 `qwen2.5:0.5b` 才算完。
- 已验证的包留了一份在家目录：`/home/hatch/ollama-linux-amd64.tar.zst`（sha256 已验，下次换机可直接用，省下载）。
- 第七次换机（2026-11-22 约 19:39）实测：cogentco 果然又回来了（/etc 随换机清空），须重删；另注意 `zstd -d 包.tar.zst` 默认写文件、不走 stdout，`zstd -d … | tar` 会拿到空输入而报错，流式解压须用 `zstd -dc`，或先解成 .tar 再 `tar -xf`。

## 第九次换机重起补充（2026-11-23 约 01:51 实测）

- cogentco 果然又回来了（/etc 随换机清空），须重删（已备份 `ubuntu.sources.bak-cogentco`，只留 azure）。
- 新坑：开机后系统有个 os-intent 重放进程在跑 `apt-get update`，占着 apt 锁；它启动时源里还有 cogentco，卡在拉 cogentco 索引上 11 分钟以上。不要杀它。绕过去：zstd 直接用本地 apt 缓存里的包 `dpkg -i /var/cache/apt/archives/zstd_1.5.5+dfsg2-2build1.1_amd64.deb`（libzstd1 已装），不走 apt update。缓存（/var/cache/apt/archives，158 个 .deb）换机后还在。
- 其余步骤与第 5/7 次相同：本地包 sha256 已验 1df9d622…，`zstd -dc` 流式解压到 /usr/local，建 ollama 用户 + systemd 服务 + 代理 drop-in，模型权重从 ~/.ollama/models 拷到 /usr/share/ollama/.ollama/models 并 chown -R ollama:ollama。
- 注意：换机后本机没有旧服务进程，不用 pkill；`pkill -f "python3 server.py"` 的模式会匹配到执行命令自身的 shell，把自己杀掉。
- 验证：/health ok=true、model_present=true；/chat 实测“你好，请用一句话介绍你自己”→“我是阿里云自主研发的超大规模语言模型，我叫通义千问。”（model=ollama-local，tokens 35/18，耗时 5.0s，$0）。

## 第十一次换机重起补充（2026-11-23 约 02:57 实测）

- cogentco 果然又回来了（/etc 随换机清空），须重删（已备份 `ubuntu.sources.bak-cogentco`，只留 azure）。
- 本次无 apt 锁问题：开机时没有系统进程占着 apt 锁；且 zstd 已装（/usr/bin/zstd），完全没走 apt。
- 其余步骤与第 9 次相同：本地包 sha256 已验 1df9d622…，`zstd -dc` 流式解压到 /usr/local，建 ollama 用户（uid 999，video/render 组）+ systemd 服务 + 代理 drop-in，模型权重从 ~/.ollama/models 拷到 /usr/share/ollama/.ollama/models 并 chown -R ollama:ollama。
- 验证：/health ok=true、model_present=true；/chat 实测“你好，请用一句话介绍你自己”→“我是阿里云自主研发的超大规模语言模型，我叫通义千问。”（model=ollama-local，tokens 35/18，耗时 8.0s，$0）。

## 第十二次换机重起补充（2026-11-23 约 05:06 实测）

- cogentco 果然又回来了（/etc 随换机清空），须重删（已备份 `ubuntu.sources.bak-cogentco`，只留 azure）。
- 本次无 apt 锁问题：开机时没有系统进程占着 apt 锁；且 zstd 已装（/usr/bin/zstd），完全没走 apt。
- 其余步骤与第 9/11 次相同：本地包 sha256 已验 1df9d622…，`zstd -dc` 流式解压到 /usr/local，建 ollama 用户（uid 999，video/render 组）+ systemd 服务 + 代理 drop-in，模型权重从 ~/.ollama/models 拷到 /usr/share/ollama/.ollama/models 并 chown -R ollama:ollama。
- 验证：/health ok=true、model_present=true；/chat 实测“你好，请用一句话介绍你自己”→“我是来自阿里云的超大规模语言模型，我叫通义千问。”（model=ollama-local，tokens 35/18，耗时 4.9s，$0）。
```


## 第十三次换机重起补充（2026-11-23 约 07:32 实测，S2-5 轮中恢复）

- Ollama 二进制已失，本地包 sha256 已验 1df9d622…，`zstd -dc` 流式解压到 /usr/local，Ollama 0.40.17；建 ollama 用户（uid 999，video/render 组）+ systemd 服务 + 代理 drop-in；权重从 ~/.ollama/models 拷到 /usr/share/ollama/.ollama/models 并 chown -R ollama:ollama。`ollama list`：qwen2.5:0.5b a8b0c5157701、qwen2.5:7b 845dbda0ea48（4.7GB，约 24 分钟，$0）、nomic-embed-text 0a109f422b47（与 S2-4 digest 一致）。
- 本次无 README 没写的新坑：zstd 已装、开机无 apt 锁进程；cogentco 仍在源里，但全程没走 apt，所以没删——下次如需 apt 仍须按 README 重删。
- 新情况：根盘 overlay 仅 7.5G，拉 nomic 时报 ENOSPC（剩 12M），回归中途一度 100%（剩 64K）。已清：apt lists（198M）、非 zstd 的 deb（约 98M，zstd deb 保留）、apt pkgcache（114M）、ffmpeg 文档源码包（12M）、未用的 cuda_v12 库目录（1.3G；本机无 GPU，/dev/nvidia* 与 /proc/driver/nvidia 均不存在、无进程映射任何 cuda 库，删后 Ollama 照常服务，安装包是恢复路径）。现剩约 1.1G。结构性提醒：7.5G 根盘装 0.5b+7b+nomic+CUDA 库本就捉襟见肘，S2-6 部署手册的环境检查单应加磁盘空间一项。
- 聊天服务：`nohup python3 server.py > server.log 2>&1 &` 重起（换机后无旧进程，不用 pkill）。验证：/health ok=true、model_present=true；/chat 实测“你好”→“你好！很高兴能与你交流。如果你有任何问题或需要帮助，请随时告诉我。”（model=ollama-local，tokens 30/19，耗时 1.7s，$0）。

## 第十四次换机重起补充（2026-11-23 约 09:18 实测）

- 本次新坑：zstd 又没了，os-intent 重放进程（apt-get install gcr，pid 4177）占着 dpkg 前端锁 10 分钟以上，20 次 dpkg -i 重试全失败（锁错误）；不要杀它、不要删锁文件。绕过去：`dpkg-deb -x` 直接解开本地缓存里的 zstd 包，不碰 dpkg 数据库——`dpkg-deb -x /var/cache/apt/archives/zstd_1.5.5+dfsg2-2build1.1_amd64.deb /tmp/zstd-pkg && cp /tmp/zstd-pkg/usr/bin/zstd /usr/bin/zstd`，zstd 1.5.5 到手；之后补跑 dpkg -i 想把 zstd 登记进数据库，同样因锁失败，不影响使用。本地包 sha256 已验 1df9d622…，`zstd -dc` 流式解压到 /usr/local，Ollama 0.40.17；建 ollama 用户（uid 999，video/render 组）+ systemd 服务 + 代理 drop-in；权重从 ~/.ollama/models 拷到 /usr/share/ollama/.ollama/models 并 chown -R ollama:ollama（家目录里只有 0.5b，380M）。
- 模型：qwen2.5:7b 845dbda0ea48（4.7GB）、nomic-embed-text 0a109f422b47（274MB，与 S2-4 digest 一致）均为 ollama pull，两 pull 合计约 30 分钟，$0；`ollama list` 三模型齐全。
- cogentco 仍在源里，但全程没走 apt，所以没删——下次如需 apt 仍须按 README 重删。
- pytest：pip3 24.0 已在，`pip3 install --break-system-packages pytest`，pytest 9.2.0（代理走 /etc/environment）。
- 满盘（本次最大坑）：新机根盘 7.5G、开局剩 7.4G，装完 Ollama（/usr/local/lib/ollama 2.4G，含 cuda_v12 1.3G + cuda_v13 1.1G + vulkan 39M）+ 三模型（5.4G）+ 家目录安装包（1.5G）后一度 100%（剩 59M）。已清：cuda_v12、cuda_v13、vulkan（本机无 GPU，/dev/nvidia* 与 /proc/driver/nvidia 均不存在，运行中 ollama 进程 maps 里无 cuda/vulkan 映射，删后重启照常服务）、apt lists（198M）、非 zstd 的 deb、/tmp/zstd-pkg；zstd deb 与安装包保留。现剩 2.0G。结构性提醒：7.5G 根盘装整套东西本就捉襟见肘，0.40.17 开始同时带 cuda_v12 和 cuda_v13 两套，S2-6 部署手册的环境检查单须加磁盘空间一项，且重起流程应把“删无用 GPU 库”写进标准步骤。
- 聊天服务：`nohup python3 server.py > server.log 2>&1 &` 重起（换机后无旧进程，不用 pkill）。验证：/health ok=true、model_present=true；/chat 实测“你好”→“你好！很高兴能与你交流。如果你有任何问题或需要帮助，请随时告诉我。”（model=ollama-local，tokens 30/19，耗时 6.8s，$0）；删 GPU 库重启后又验了一遍，/health、/chat 均正常。

## 第十五次换机重起补充（2026-11-23 约 13:29 实测）

- 本次新坑有三：① tar 包解出来的 `/usr/local/lib/ollama` 目录权限是 770（root:root），ollama 用户进不去，llama-server 报 "binary not found"，/chat 报 model_unavailable（诚实门 503，不出假回复）；修法 `chmod 755 /usr/local/lib/ollama`，之后 ollama 用户可执行 llama-server --version，/chat 恢复。教训：装完先以 ollama 用户跑一次 llama-server --version 验证，不要等 /chat 失败才发现。② 修权限时 `systemctl restart ollama` 把正在拉的 7b（13%，590MB）打断，续传文件损坏，之后续拉在 manifest 阶段秒挂 EOF（nomic 干净拉取正常，定位到是 7b 续传状态问题）；修法删掉 `sha256-2bada8a74506…-partial` 及 `-partial-0`…`-partial-15` 后从头重拉，约 30 分钟拉完。教训：拉模型期间绝不重启 ollama 服务；断过的续传文件坏了就删掉重拉，别硬续。③ 本机预装 pytest 7.4.4（Debian 包），pip 常规安装升不到 9.2.0（pluggy 1.4.0 无 RECORD，卸载失败）；用 `pip3 install --break-system-packages --ignore-installed pytest` 升到 9.2.0。
- 其余与第 14 次相同：本地包 sha256 已验 1df9d622…，`zstd -dc` 流式解压到 /usr/local，cogentco 已删（只留 azure，本次没走 apt update 也先删了），zstd 经 `dpkg-deb -x` 从本地缓存取回（未碰 dpkg 锁），建 ollama 用户（uid 999，video/render 组）+ systemd 服务 + 代理 drop-in，0.5b 家目录拷回并 `chown -R ollama:ollama`；cuda_v12/v13 + vulkan 已删（约 2.4G），apt lists 已清。
- 模型：qwen2.5:0.5b a8b0c5157701（家目录拷回）、qwen2.5:7b 845dbda0ea48（4.7GB，重拉）、nomic-embed-text 0a109f422b47（274MB，重拉），digest 与 S2-4 一致；`ollama list` 三模型齐全。
- 聊天服务：`nohup python3 server.py > server.log 2>&1 &` 重起（换机后无旧进程，不用 pkill）。验证：/health ok=true、model_present=true（三模型在列）；/chat 实测“你好，请用一句话介绍你自己”→“我是来自阿里云的超大规模语言模型，我叫通义千问。”（model=ollama-local，tokens 35/18，耗时 7.9s，$0）。根盘剩 1.9G。

## 第十九次换机重起补充（2026-11-23 约 19:31 实测）

- 本次无新坑，老步骤一次走通：zstd 1.5.5 已装、开机无 apt 锁进程；cogentco 已删（只留 azure，备份 ubuntu.sources.bak-cogentco）；本地包 sha256 已验 1df9d622…，`zstd -dc` 流式解压到 /usr/local，Ollama 0.40.17；建 ollama 用户（uid 999，video/render 组）+ systemd 服务 + 代理 drop-in（取自 /etc/environment）；0.5b 家目录拷回并 `chown -R ollama:ollama`；cuda_v12/v13 + vulkan 已删（约 2.4G，标准步骤）。
- 与第 15 次不同的一点：这次 tar 包解出来的 `/usr/local/lib/ollama` 权限直接就是 755（不是 770），llama-server 以 ollama 用户一次跑通（version 0.9.0-dev）；但 770 的教训仍保留——装完先以 ollama 用户跑一次 llama-server --version 再往下走。
- 模型：qwen2.5:0.5b a8b0c5157701（家目录拷回，380M）、qwen2.5:7b 845dbda0ea48（4.7GB，重拉，约 28 分钟，2.6 MB/s）、nomic-embed-text 0a109f422b47（274MB，重拉，约 2 分钟），digest 与 S2-4 一致；`ollama list` 三模型齐全。拉模型期间未重启 ollama 服务（第 15 次教训）。
- 聊天服务：`nohup python3 server.py > server.log 2>&1 &` 重起（换机后无旧进程，不用 pkill）。验证：/health ok=true、model_present=true（三模型在列）；/chat 实测“你好，请用一句话介绍你自己”→“我是来自阿里云的超大规模语言模型，我叫通义千问。”（model=ollama-local，tokens 35/18，耗时 6.4s，$0）。根盘剩 1.9G。
- 注意：第 16/17/18 次更换的恢复未在 README 留记录（本次只补第 19 次；三轮的细节无据可写，不编）。18:11 轮曾有一次恢复在进行（7b 重拉中），被 19:31 这次换机清掉，本次从头重装。

## 第二十次换机重起补充（2026-11-23 约 21:32 实测）

- 本次无新坑，老步骤一次走通：zstd 1.5.5 已装、开机无 apt 锁进程；cogentco 已删（只留 azure，备份 ubuntu.sources.bak-cogentco）；本地包 sha256 已验 1df9d622…，`zstd -dc` 流式解压到 /usr/local，Ollama 0.40.17；建 ollama 用户（uid 999，video/render 组）+ systemd 服务 + 代理 drop-in（取自 /etc/environment）；0.5b 家目录拷回并 `chown -R ollama:ollama`；cuda_v12/v13 + vulkan 已删（约 2.4G，标准步骤）。
- 与第 15 次不同的一点：这次 tar 包解出来的 `/usr/local/lib/ollama` 权限直接就是 755（不是 770），llama-server 以 ollama 用户一次跑通（version 0.9.0-dev）；但 770 的教训仍保留——装完先以 ollama 用户跑一次 llama-server --version 再往下走。
- 磁盘时序教训（本次新发现）：拉 7b 前根盘剩 4.2G，按剩余量算刚好不够（7b 剩余约 4.1G + nomic 0.27G），拉到一半会 ENOSPC；这次在拉取进行中先清了 cuda_v12/v13 + vulkan（约 2.4G），清之前核过运行中的 ollama 进程 maps 里无 cuda/vulkan 映射、且 /dev/nvidia* 与 /proc/driver/nvidia 均不存在，清后服务照常、拉取未断。教训：以后拉模型前先看磁盘余量，不够就先清 GPU 库再拉，不要等拉到一半再救。
- 模型：qwen2.5:0.5b a8b0c5157701（家目录拷回，380M）、qwen2.5:7b 845dbda0ea48（4.7GB，重拉，约 25 分钟，2.5 MB/s）、nomic-embed-text 0a109f422b47（274MB，重拉，约 2 分钟），digest 与 S2-4 一致；`ollama list` 三模型齐全。拉模型期间未重启 ollama 服务（第 15 次教训）。
- 聊天服务：`nohup python3 server.py > server.log 2>&1 &` 重起（换机后无旧进程，不用 pkill）。验证：/health ok=true、model_present=true（三模型在列）；/chat 实测“你好，请用一句话介绍你自己”→“我是来自阿里云的超大规模语言模型，我叫通义千问。”（model=ollama-local，tokens 35/18，耗时 8.2s，$0）。根盘剩 1.9G。

## 第二十一次换机重起补充（2026-11-23 约 23:32 换机，2026-11-24 约 00:20 恢复完成）

- 本次新坑：`useradd -r` 不带 `-m/-d` 不建家目录，`ollama serve` 找不到 `/home/ollama/.ollama/id_ed25519`，报 `could not create directory mkdir /home/ollama: permission denied`，服务反复重启（exit 1）。修法：`usermod -d /usr/share/ollama ollama` + `chown ollama:ollama /usr/share/ollama`，服务随即 active。教训：手工建 ollama 用户须把家目录指到 `/usr/share/ollama`（官方 install.sh 就是这么建的），否则模型目录与 HOME 分裂；装完先看 `systemctl status ollama` 是否 active，不要等 `ollama list` 连不上才查日志。
- 其余老步骤一次走通：zstd 1.5.5 已装、开机无 apt 锁进程；cogentco 已删（只留 azure，备份 ubuntu.sources.bak-cogentco）；本地包 sha256 已验 1df9d622…，`zstd -dc` 流式解压到 /usr/local，Ollama 0.40.17；建 ollama 用户（uid 999，video/render 组）+ systemd 服务 + 代理 drop-in（取自 /etc/environment）；0.5b 家目录拷回并 `chown -R ollama:ollama`。
- 与第 15 次不同的一点：这次 tar 包解出来的 `/usr/local/lib/ollama` 权限直接就是 755（不是 770），llama-server 以 ollama 用户一次跑通（version 0.9.0-dev）；但 770 的教训仍保留——装完先以 ollama 用户跑一次 llama-server --version 再往下走。
- 磁盘时序（第二十次的教训这次用上了）：装完 Ollama 后根盘剩 5.0G，7b（4.7G）+ nomic（0.27G）刚好不够；这次在拉模型前先清了 cuda_v12/v13 + vulkan（约 2.4G，清之前核过运行中的 ollama 进程 maps 里无 cuda/vulkan 映射、且 /dev/nvidia* 与 /proc/driver/nvidia 均不存在），清后剩 6.8G 再拉。拉取期间未重启 ollama 服务（第 15 次教训）。
- 模型：qwen2.5:0.5b a8b0c5157701（家目录拷回，380M）、qwen2.5:7b 845dbda0ea48（4.7GB，重拉，约 28 分钟）、nomic-embed-text 0a109f422b47（274MB，重拉，约 10 秒），digest 与 S2-4 一致；`ollama list` 三模型齐全。注意：7b 拉取后期明显变慢（前段约 2.5 MB/s，收尾约 0.7 MB/s），partial 文件是稀疏文件、表观大小早早就到 4.68G，看 du 才是真实进度；别因表观大小不动就误判卡死、也别中途杀掉重拉。
- 聊天服务：`nohup python3 server.py > server.log 2>&1 &` 重起（换机后无旧进程，不用 pkill）。验证：/health ok=true、model_present=true（三模型在列）；/chat 实测“你好，请用一句话介绍你自己”→“我是阿里云自主研发的超大规模语言模型，我叫通义千问。”（model=ollama-local，tokens 35/18，耗时 5.0s，$0）。根盘剩 1.8G。

## 第二十二次换机重起补充（2026-11-24 约 01:34 换机，约 02:20 恢复完成）

- 770 又回来了：这次 tar 包解出来的 `/usr/local/lib/ollama` 权限又是 770（第 19/20/21 次都是 755 直接可用），已在起服务前 `chmod 755` 修掉，之后 ollama 用户跑 llama-server --version（0.9.0-dev）一次通过。教训不变：每次装完先看权限、先以 ollama 用户跑一次 llama-server --version 再往下走，别赌这次是不是 755。
- useradd 这次按官方形式一次建对：`useradd -r -s /bin/false -U -m -d /usr/share/ollama ollama`（带 `-m -d`），家目录正常建出，服务第一次起就 active；第 21 次的坑（`useradd -r` 不带 `-m/-d` 不建家目录、ollama serve 找不到 id_ed25519 反复重启）这次没重现。教训：手工建用户必须带 `-m -d /usr/share/ollama`，装完先看 `systemctl status ollama` 是否 active。
- 其余老步骤一次走通：zstd 1.5.5 已装、开机无 apt 锁进程；cogentco 已删（只留 azure，备份 ubuntu.sources.bak-cogentco）；本地包 sha256 已验 1df9d622…，`zstd -dc` 流式解压到 /usr/local，Ollama 0.40.17；建 ollama 用户（uid 999，video/render 组）+ systemd 服务 + 代理 drop-in（取自 /etc/environment）；0.5b 家目录拷回并 `chown -R ollama:ollama`。
- 磁盘时序（第二十次的教训）：装完 Ollama 后根盘剩 5.0G，7b（4.7G）+ nomic（0.27G）刚好不够；这次在拉模型前先清了 cuda_v12/v13 + vulkan（约 2.4G，清之前核过运行中的 ollama 进程 maps 里无 cuda/vulkan 映射、且 /dev/nvidia* 与 /proc/driver/nvidia 均不存在），清后剩 6.4G 再拉。拉取期间未重启 ollama 服务（第 15 次教训）。
- 模型：qwen2.5:0.5b a8b0c5157701（家目录拷回，380M）、qwen2.5:7b 845dbda0ea48（4.7GB，重拉，约 28 分钟，约 2.5 MB/s）、nomic-embed-text 0a109f422b47（274MB，重拉，约 105 秒），digest 与 S2-4 一致；`ollama list` 三模型齐全。注意：7b 的 partial 文件是稀疏文件、表观大小早早就到 4.68G，看 du 才是真实进度；别因表观大小不动就误判卡死、也别中途杀掉重拉。
- 聊天服务：7b 拉取期间先起（只用 0.5b，不动 Ollama 服务），`nohup python3 server.py > server.log 2>&1 &`（换机后无旧进程，不用 pkill）。验证：/health ok=true、model_present=true（三模型在列）；/chat 实测“你好，请用一句话介绍你自己”→“我是阿里云自主研发的超大规模语言模型，我叫通义千问。”（model=ollama-local，tokens 35/18，耗时 6.7s，$0）。根盘剩 1.9G。

## 第二十三次换机重起补充（2026-11-24 约 03:35 换机，约 04:22 恢复完成）

- 本次新坑（启动命令的 shell 写法）：`cd 目录 && nohup python3 server.py > server.log 2>&1 &` 这样写，`&` 会把整个 `cd && …` 列表放进后台子 shell，主 shell 根本没 cd，相对路径的 `python3 server.py` 就会在 /home/hatch 下报错 `can't open file '/home/hatch/server.py'`，服务起不来（/health 连不上）。第一次起服务就栽在这上面，日志里只有 22 次留下的旧 "listening" 行，容易误判服务曾起来过。修法：用 setsid 形式一次起对——`cd ~/workspace/Jarvis/04_源代码/jarvis-chat && setsid nohup python3 server.py > server.log 2>&1 < /dev/null & disown`（cd 在后台子 shell 里生效，setsid 让服务脱离 exec 会话，runtime 的 drain-timeout 清理杀不到它），随后 /health 立即 ok。教训：起聊天服务优先用绝对路径或上面这行 setsid 形式；起完先 curl /health，不要只看日志行（日志可能是上台机留下的旧文件）。
- zstd 这次又没了：开机有 os-intent 重放进程（apt-get install cpu-checker）在占 apt/dpkg 锁，不要杀它；按第 14 次的办法，`dpkg-deb -x /var/cache/apt/archives/zstd_1.5.5+dfsg2-2build1.1_amd64.deb /tmp/zstd-pkg && cp /tmp/zstd-pkg/usr/bin/zstd /usr/bin/zstd`，zstd 1.5.5 到手，全程没走 apt。cogentco 已删（只留 azure，备份 ubuntu.sources.bak-cogentco）。
- 其余老步骤一次走通：本地包 sha256 已验 1df9d622…，`zstd -dc` 流式解压到 /usr/local，Ollama 0.40.17；useradd 按官方形式一次建对（`useradd -r -s /bin/false -U -m -d /usr/share/ollama ollama`，带 `-m -d`，第 21 次的坑没重现）；systemd 服务 + 代理 drop-in（取自 /etc/environment），服务第一次起就 active；0.5b 家目录拷回并 `chown -R ollama:ollama`。
- 与第 22 次相同：这次 tar 包解出来的 `/usr/local/lib/ollama` 权限又是 770（第 19/20/21 次是 755），起服务前 `chmod 755` 修掉，之后 ollama 用户跑 llama-server --version（0.9.0-dev）一次通过。教训不变：每次装完先看权限、先以 ollama 用户跑一次 llama-server --version 再往下走，别赌。
- 磁盘时序（第二十次的教训）：装完 Ollama 后根盘剩 5.2G，7b（4.7G）+ nomic（0.27G）刚好不够；这次在拉模型前先清了 cuda_v12/v13 + vulkan（约 2.4G，清之前核过运行中的 ollama 进程 maps 里无 cuda/vulkan 映射、且 /dev/nvidia* 与 /proc/driver/nvidia 均不存在），清后剩 7.0G 再拉。拉取期间未重启 ollama 服务（第 15 次教训）。
- 模型：qwen2.5:0.5b a8b0c5157701（家目录拷回，380M）、qwen2.5:7b 845dbda0ea48（4.7GB，重拉，约 29 分钟，约 2.7–2.9 MB/s，收尾变慢）、nomic-embed-text 0a109f422b47（274MB，重拉，约 2 分钟），digest 与 S2-4 一致；`ollama list` 三模型齐全。注意：7b 的 partial 文件是稀疏文件、表观大小早早就到 4.68G，看 du 才是真实进度；别因表观大小不动就误判卡死、也别中途杀掉重拉。
- 聊天服务：7b 拉取期间先起（只用 0.5b，不动 Ollama 服务），setsid 形式（见上）。验证：/health ok=true、model_present=true（三模型在列）；/chat 实测“你好，请用一句话介绍你自己”→“我是来自阿里云的超大规模语言模型，我叫通义千问。”（model=ollama-local，tokens 35/18，耗时 4.8s，$0）。根盘剩 1.9G。

## 第二十五次换机重起补充（2026-11-24 约 05:03 换机，约 05:45 恢复完成）

- 注意：第二十四次换机发生在其间、恢复未派发，那台机器已经没了——本次直接在当前（第 25 台）机器上恢复，24 次无据可写，不编。
- zstd 这次又没了：开机有 os-intent 重放进程（apt-get install libgtk-4-bin）在占 apt/dpkg 锁，不要杀它；按第 14/23 次的办法，`dpkg-deb -x /var/cache/apt/archives/zstd_1.5.5+dfsg2-2build1.1_amd64.deb /tmp/zstd-pkg && cp /tmp/zstd-pkg/usr/bin/zstd /usr/bin/zstd`，zstd 1.5.5 到手，全程没走 apt。cogentco 已删（只留 azure，备份 ubuntu.sources.bak-cogentco）。
- 其余老步骤一次走通：本地包 sha256 已验 1df9d622…，`zstd -dc` 流式解压到 /usr/local，Ollama 0.40.17；useradd 按官方形式一次建对（`useradd -r -s /bin/false -U -m -d /usr/share/ollama ollama`，带 `-m -d`，第 21 次的坑没重现）；systemd 服务 + 代理 drop-in（取自 /etc/environment），服务第一次起就 active；0.5b 家目录拷回并 `chown -R ollama:ollama`。
- 与第 22/23 次相同：这次 tar 包解出来的 `/usr/local/lib/ollama` 权限又是 770（第 19/20/21 次是 755），起服务前 `chmod 755` 修掉，之后 ollama 用户跑 llama-server --version（0.9.0-dev）一次通过。教训不变：每次装完先看权限、先以 ollama 用户跑一次 llama-server --version 再往下走，别赌。
- 磁盘时序（第二十次的教训）：装完 Ollama 后根盘剩 5.1G，7b（4.7G）+ nomic（0.27G）刚好不够；这次在拉模型前先清了 cuda_v12/v13 + vulkan（约 2.4G，清之前核过运行中的 ollama 进程 maps 里无 cuda/vulkan 映射、且 /dev/nvidia* 与 /proc/driver/nvidia 均不存在），清后剩 5.9G 再拉。拉取期间未重启 ollama 服务（第 15 次教训）。
- 模型：qwen2.5:0.5b a8b0c5157701（家目录拷回，380M）、qwen2.5:7b 845dbda0ea48（4.7GB，重拉，约 26 分钟）、nomic-embed-text 0a109f422b47（274MB，重拉，约 25 秒），digest 与 S2-4 一致；`ollama list` 三模型齐全。注意：7b 的 partial 文件是稀疏文件、表观大小早早就到 4.68G，看 du 才是真实进度；别因表观大小不动就误判卡死、也别中途杀掉重拉。
- 聊天服务：7b 拉取期间先起（只用 0.5b，不动 Ollama 服务），setsid 形式（第 23 次的教训）。补充：起服务的 exec 调用会报 output_drain_timeout——那只是因为 server.py 子进程还在跑，不是起失败；不要因此去杀它，用 curl /health 与 /chat 直接验服务。验证：/health ok=true、model_present=true（三模型在列）；/chat 实测“你好，请用一句话介绍你自己”→“我是来自阿里云的超大规模语言模型，我叫通义千问。”（model=ollama-local，tokens 35/18，耗时 2.4s，$0），三模型齐后又验了一次“你好”→正常回复（30/16 token，1.2s，$0）。根盘剩 1.8G。

## 第二十七次换机重起补充（2026-11-24 约 07:36 换机，约 08:09 恢复完成）

- 注意：第二十六次换机（约 07:06–07:08）的恢复做到一半被本次换机清掉——26 号机上恢复约 07:16 开始，7b 已拉到 51%（2.4GB，2.5 MB/s），约 07:36 第 27 次换机，uptime 归零、/tmp 清空、ollama 用户消失，26 号机的恢复无完成记录；本次直接在当前（第 27 台）机器上从头恢复，26 次无据可写，不编。
- 本次新坑（apt 源文件写不动）：这台机的 `/etc/apt/sources.list.d/ubuntu.sources` 是 nobody 拥有的 overlay metacopy，就地改写（sed/python > 文件）连 root 都报 Permission denied，chown 也报 Operation not permitted；但目录可写，修法是先 `rm` 掉该文件、再用备份内容 sed 掉 cogentco 后 `tee` 重建（26 号机同样如此，备份 ubuntu.sources.bak-cogentco 已留）。教训：删 cogentco 别再用就地改写，直接 rm + 重建。
- zstd 这次又没了：开机有 os-intent 重放进程（apt-get update）在占 apt/dpkg 锁，不要杀它；按第 14/23/25 次的办法，`dpkg-deb -x /var/cache/apt/archives/zstd_1.5.5+dfsg2-2build1.1_amd64.deb /tmp/zstd-pkg && cp /tmp/zstd-pkg/usr/bin/zstd /usr/bin/zstd`，zstd 1.5.5 到手，全程没走 apt。cogentco 已删（只留 azure，备份 ubuntu.sources.bak-cogentco）。
- 其余老步骤一次走通：本地包 sha256 已验 1df9d622…，`zstd -dc` 流式解压到 /usr/local，Ollama 0.40.17；useradd 按官方形式一次建对（`useradd -r -s /bin/false -U -m -d /usr/share/ollama ollama`，带 `-m -d`，第 21 次的坑没重现）；systemd 服务 + 代理 drop-in（取自 /etc/environment），服务第一次起就 active；0.5b 家目录拷回并 `chown -R ollama:ollama`。
- 与第 19/20/21/26 次相同：这次 tar 包解出来的 `/usr/local/lib/ollama` 权限直接就是 755（第 22/23/25 次是 770），llama-server 以 ollama 用户一次跑通（version 0.9.0-dev）；但 770 的教训仍保留——装完先看权限、先以 ollama 用户跑一次 llama-server --version 再往下走，别赌。
- 磁盘时序（第二十次的教训）：装完 Ollama 后根盘剩 5.6G，7b（4.7G）+ nomic（0.27G）刚好不够；这次在拉模型前先清了 cuda_v12/v13 + vulkan（约 2.4G，清之前核过运行中的 ollama 进程 maps 里无 cuda/vulkan 映射、且 /dev/nvidia* 与 /proc/driver/nvidia 均不存在），清后剩 6.7G 再拉。拉取期间未重启 ollama 服务（第 15 次教训）。
- 模型：qwen2.5:0.5b a8b0c5157701（家目录拷回，380M）、qwen2.5:7b 845dbda0ea48（4.7GB，重拉，约 28 分钟，2.5–2.6 MB/s，收尾变慢）、nomic-embed-text 0a109f422b47（274MB，重拉，约 2 分钟），digest 与 S2-4 一致；`ollama list` 三模型齐全。注意：7b 的 partial 文件是稀疏文件、表观大小早早就到 4.68G，看 du 才是真实进度；别因表观大小不动就误判卡死、也别中途杀掉重拉。
- 聊天服务：7b 拉取期间先起（只用 0.5b，不动 Ollama 服务），setsid 形式（第 23 次的教训）。验证：/health ok=true、model_present=true（三模型在列）；/chat 实测“你好，请用一句话介绍你自己”→“我是阿里云自主研发的超大规模语言模型，我叫通义千问。”（model=ollama-local，tokens 35/18，耗时 5.6s，$0），三模型齐后又验了一次“你好”→正常回复（30/19 token，1.7s，$0）。根盘剩 1.9G。

## 默认模型切换（2026-11-24 08:41，用户决定）

- 用户在 05:09、05:46、07:15 三次被问要不要换 7b 均未答，08:41 点了“换成 7b 试试”与“换 7b 做默认聊天模型”。
- 改动只有一行：`../jarvis-s2-2/config.yaml` 里 `providers.ollama-local.model` 由 `qwen2.5:0.5b` 改为 `qwen2.5:7b`；重启聊天服务（kill 旧 server.py PID 2361，setsid 形式重起）即生效。换机恢复时仍按老流程拉三模型，聊天默认走 7b。
- 验证：/health ok=true、router_mode=live；/chat 实测“你好，请用一句话介绍你自己”→“你好，我叫Qwen，是来自阿里云的大规模语言模型，很高兴为你服务。”（model=ollama-local，tokens 35/21，耗时约 75 秒，$0）；`ollama ps` 见 qwen2.5:7b 845dbda0ea48 在跑（5.1GB，100% CPU）。注意：7b 仍自称 Qwen（同系列换大号，品牌没变）；纯 CPU 上明显慢于 0.5b（约 75 秒 vs 2–6 秒），介意速度可随时换回 0.5b（同一行改回去）。
- 用户同日补充方向：想要“自己的本地模型”，其它模型只作辅助成长。现状：Jarvis 架构上模型本就是可替换件（本行配置即证明），但“自己的模型”即在自有数据上微调出的模型，目前尚无训练管线、无 GPU（本虚拟机纯 CPU、根盘 7.5G），须等 S2-7 实体机部署盘点硬件后再定。

## 第二十八次换机重起补充（2026-11-24 约 09:28 换机，约 10:24 恢复完成）

- 本次新坑：以 root 身份读运行中 ollama 进程的 /proc/<pid>/maps 报 Permission denied（本机可能开了 hidepid/ptrace_scope），清 GPU 库前核映射的办法走不通。替代核查：/dev/nvidia* 与 /proc/driver/nvidia 均不存在 + 删库后 ollama 照常加载 7b、/chat 正常，证明删库安全。教训：maps 读不到时不要硬核，改用"无 GPU 设备文件 + 删后加载验证"两步确认。
- 小发现：df 读数在拷 0.5b 前后有抖动（6.9G → 6.6G → 6.9G → 6.5G），overlay 记账有延迟/抖动；拉模型前以最近一次 df 为准即可，余量够就拉，不必追单次读数。
- 其余老步骤一次走通：zstd 这次已装（/usr/bin/zstd），全程没走 apt；cogentco 仍在源里（nobody 拥有的 overlay metacopy，就地改写仍报 Permission denied），按第 27 次的办法 rm + tee 重建（只留 azure，备份 ubuntu.sources.bak-cogentco）；本地包 sha256 已验 1df9d622…，`zstd -dc` 流式解压到 /usr/local，Ollama 0.40.17；useradd 按官方形式一次建对（`useradd -r -s /bin/false -U -m -d /usr/share/ollama ollama`，带 `-m -d`，第 21 次的坑没重现）；systemd 服务 + 代理 drop-in（取自 /etc/environment），服务第一次起就 active；0.5b 家目录拷回并 `chown -R ollama:ollama`。
- 与第 22/23/25 次相同：这次 tar 包解出来的 `/usr/local/lib/ollama` 权限又是 770（第 19/20/21/27 次是 755），起服务前 `chmod 755` 修掉，之后 ollama 用户跑 llama-server --version（0.9.0-dev）一次通过。教训不变：每次装完先看权限、先以 ollama 用户跑一次 llama-server --version 再往下走，别赌。
- 磁盘时序（第二十次的教训）：开局根盘剩 6.9G，装完 Ollama 后剩 5.0G，7b（4.7G）+ nomic（0.27G）刚好不够；这次在拉模型前先清了 cuda_v12/v13 + vulkan（约 2.4G），清后剩 6.6G 再拉。拉取期间未重启 ollama 服务（第 15 次教训）。
- 模型：qwen2.5:0.5b a8b0c5157701（家目录拷回，380M）、qwen2.5:7b 845dbda0ea48（4.7GB，重拉，约 28.5 分钟，前段 4.1–7.1 MB/s、后段约 2.8 MB/s，收尾变慢）、nomic-embed-text 0a109f422b47（274MB，重拉，约 96 秒），digest 与 S2-4 一致；`ollama list` 三模型齐全。注意：7b 的 partial 文件是稀疏文件、表观大小早早就到 4.68G，看 du 才是真实进度；别因表观大小不动就误判卡死、也别中途杀掉重拉。
- 聊天服务：7b 拉完后才起（默认模型已是 7b，见下条；7b 未到之前起服务 /chat 会报 503），setsid 形式（第 23 次的教训）。验证：/health ok=true、model_present=true（三模型在列）；/chat 实测"你好，请用一句话介绍你自己"→"你好，我叫Qwen，是来自阿里云的大规模语言模型，很高兴为你服务。"（model=ollama-local，tokens 35/21，耗时 58.4s，$0）；`ollama ps` 见 qwen2.5:7b 845dbda0ea48 在跑（5.1GB，100% CPU）。根盘剩 1.8G。
- 默认模型已是 7b：本次恢复按 2026-11-24 08:41 用户决定（config.yaml 改动在提交 9b73572）拉齐三模型，聊天默认走 7b；7b 仍自称 Qwen，纯 CPU 上约 58 秒，比 0.5b（2–6 秒）慢得多，介意速度可随时换回 0.5b（同一行改回去）。

## 第三十次换机重起补充（2026-11-24 约 11:54 换机，约 13:21 恢复完成）

- 注意：第二十九次换机发生在其间、恢复未派发，那台机器已经没了——本次直接在当前（第 30 台）机器上恢复，29 次无据可写，不编。
- 本次无新坑，老步骤一次走通：zstd 1.5.5 已装、开机无 apt 锁进程；cogentco 仍在源里，但全程没走 apt，所以没删——下次如需 apt 仍须按 README 重删（若源文件是 nobody 拥有的 overlay metacopy，就地改写报 Permission denied，须 rm + tee 重建，第 27 次的办法）；本地包 sha256 已验 1df9d622…，`zstd -dc` 流式解压到 /usr/local，Ollama 0.40.17；useradd 按官方形式一次建对（`useradd -r -s /bin/false -U -m -d /usr/share/ollama ollama`，带 `-m -d`）；systemd 服务 + 代理 drop-in（取自 /etc/environment），服务第一次起就 active；0.5b 家目录拷回并 `chown -R ollama:ollama`。
- 与第 22/23/25/28 次相同：这次 tar 包解出来的 `/usr/local/lib/ollama` 权限又是 770，起服务前 `chmod 755` 修掉，之后 ollama 用户跑 llama-server --version（0.9.0-dev）一次通过。教训不变：每次装完先看权限、先以 ollama 用户跑一次 llama-server --version 再往下走，别赌。
- 磁盘时序（第二十次的教训）：装完 Ollama 后根盘剩 4.6G，7b（4.7G）+ nomic（0.27G）不够；这次在拉模型前先清了 cuda_v12/v13 + vulkan（约 2.4G，清之前核过 /dev/nvidia* 与 /proc/driver/nvidia 均不存在），清后剩 6.5G 再拉。拉取期间未重启 ollama 服务（第 15 次教训）。
- 模型：qwen2.5:0.5b a8b0c5157701（家目录拷回，380M）、qwen2.5:7b 845dbda0ea48（4.7GB，重拉，约 27 分钟，前段约 4.1 MB/s、后段约 2.3–2.7 MB/s，收尾变慢）、nomic-embed-text 0a109f422b47（274MB，重拉，约 100 秒），digest 与 S2-4 一致；`ollama list` 三模型齐全。注意：7b 的 partial 文件是稀疏文件、表观大小早早就到 4.68G，看 du 才是真实进度；别因表观大小不动就误判卡死、也别中途杀掉重拉。
- 聊天服务：7b 拉完后才起（默认模型已是 7b；7b 未到之前起服务 /chat 会报 503），setsid 形式（第 23 次的教训）。起服务那次 exec 报 output_drain_timeout，是已知情况（第 25 次的教训：server.py 子进程还在跑，不是起失败），/health 当即 ok=true，不用杀它。验证：/health ok=true、model_present=true（三模型在列）；/chat 实测"你好，请用一句话介绍你自己"→"你好，我叫Qwen，是来自阿里云的大规模语言模型，很高兴为你服务。"（model=ollama-local，tokens 35/21，耗时 60.8s，$0）；`ollama ps` 见 qwen2.5:7b 845dbda0ea48 在跑（5.1GB，100% CPU）。根盘剩 1.8G。

## 第三十一次换机重起补充（2026-11-24 约 14:11 发现换机，约 14:51 恢复完成）

- 本次新坑（/usr/share/ollama 目录归属）：恢复时先 `sudo mkdir -p /usr/share/ollama` 再 `useradd -r -s /bin/false -U -m -d /usr/share/ollama ollama`，useradd 报 "home directory already exists, not copying skel"，目录仍属 root:root，ollama serve 建 .ollama 失败 `mkdir /usr/share/ollama/.ollama: permission denied`，服务反复重启（exit 1，第 21 次的坑换了个样子）。修法：`chown ollama:ollama /usr/share/ollama` 后服务一次 active。教训：别先 sudo mkdir 造家目录，让 useradd -m 自己建；若目录已存在，建完用户立即 chown，装完先看 `systemctl status ollama` 是否 active。
- 其余老步骤一次走通：zstd 1.5.5 已装、开机无 apt 锁进程；cogentco 仍在源里，但全程没走 apt，所以没删——下次如需 apt 仍须按 README 重删（若源文件是 nobody 拥有的 overlay metacopy，就地改写报 Permission denied，须 rm + tee 重建，第 27 次的办法）；本地包 sha256 已验 1df9d622…，`zstd -dc` 流式解压到 /usr/local，Ollama 0.40.17；useradd 按官方形式一次建对（`useradd -r -s /bin/false -U -m -d /usr/share/ollama ollama`，带 `-m -d`）；systemd 服务 + 代理 drop-in（取自 /etc/environment），服务第一次起就 active（修完目录归属后）；0.5b 家目录拷回并 `chown -R ollama:ollama`。
- 与第 19/20/21/27 次相同：这次 tar 包解出来的 `/usr/local/lib/ollama` 权限直接就是 755（第 22/23/25/28/30 次是 770），llama-server 以 ollama 用户一次跑通（version 0.9.0-dev）；但 770 的教训仍保留——装完先看权限、先以 ollama 用户跑一次 llama-server --version 再往下走，别赌。
- 磁盘时序（第二十次的教训）：装完 Ollama 后根盘剩 5.0G，7b（4.7G）+ nomic（0.27G）不够；这次在拉模型前先清了 cuda_v12/v13 + vulkan（约 2.4G，清之前核过 /dev/nvidia* 与 /proc/driver/nvidia 均不存在；/proc/<pid>/maps 读法在第 28 次已确认走不通，改用"无 GPU 设备文件 + 删后加载验证"），清后剩 6.8G 再拉，7b 加载正常、/chat 正常，证明删库安全。拉取期间未重启 ollama 服务（第 15 次教训）。
- 模型：qwen2.5:0.5b a8b0c5157701（家目录拷回，380M）、qwen2.5:7b 845dbda0ea48（4.7GB，重拉，约 27 分钟，收尾变慢）、nomic-embed-text 0a109f422b47（274MB，重拉，约 100 秒），digest 与 S2-4 一致；`ollama list` 三模型齐全。注意：7b 的 partial 文件是稀疏文件、表观大小早早就到 4.68G，看 du 才是真实进度；别因表观大小不动就误判卡死、也别中途杀掉重拉。
- 聊天服务：7b 拉完后才起（默认模型已是 7b；7b 未到之前起服务 /chat 会报 503），setsid 形式（第 23 次的教训）。起服务那次 exec 报 output_drain_timeout，是已知情况（第 25 次的教训：server.py 子进程还在跑，不是起失败），/health 当即 ok=true，不用杀它。验证：/health ok=true、model_present=true（三模型在列）；/chat 实测"你好，请用一句话介绍你自己"→"你好，我叫Qwen，是来自阿里云的大规模语言模型，很高兴为你服务。"（model=ollama-local，tokens 35/21，耗时 67.6s，$0）；`ollama ps` 见 qwen2.5:7b 845dbda0ea48 在跑（5.1GB，100% CPU）。根盘剩 1.8G。

## 第三十二次换机重起补充（2026-11-24 约 15:03 换机，约 15:44 恢复完成）

- 本次无新坑，老步骤一次走通：第 31 次的坑（先 sudo mkdir 造 /usr/share/ollama 致属 root）这次没重现——没先 mkdir，直接 `useradd -r -s /bin/false -U -m -d /usr/share/ollama ollama`，家目录一次建对（ollama:ollama），服务第一次起就 active。zstd 这次又没了，开机无 apt 锁进程；按第 14/23/25 次的办法，`dpkg-deb -x` 从本地缓存取回 zstd 1.5.5，全程没走 apt；cogentco 仍在源里，全程没走 apt所以没删——下次如需 apt 仍须按 README 重删（若源文件是 nobody 拥有的 overlay metacopy，就地改写报 Permission denied，须 rm + tee 重建，第 27 次的办法）。
- 其余老步骤一次走通：本地包 sha256 已验 1df9d622…，`zstd -dc` 流式解压到 /usr/local，Ollama 0.40.17；systemd 服务 + 代理 drop-in（取自 /etc/environment），服务第一次起就 active；0.5b 家目录拷回并 `chown -R ollama:ollama`。
- 与第 19/20/21/27/31 次相同：这次 tar 包解出来的 `/usr/local/lib/ollama` 权限直接就是 755（第 22/23/25/28/30 次是 770），llama-server 以 ollama 用户一次跑通（version 0.9.0-dev）；但 770 的教训仍保留——装完先看权限、先以 ollama 用户跑一次 llama-server --version 再往下走，别赌。
- 磁盘时序（第二十次的教训）：开局根盘剩 7.4G，装完 Ollama 后剩 5.4G，7b（4.7G）+ nomic（0.27G）不够；这次在拉模型前先清了 cuda_v12/v13 + vulkan（约 2.4G，清之前核过 /dev/nvidia* 与 /proc/driver/nvidia 均不存在；/proc/<pid>/maps 读法在第 28 次已确认走不通，改用"无 GPU 设备文件 + 删后加载验证"），清后剩 6.6G 再拉，7b 加载正常、/chat 正常，证明删库安全。拉取期间未重启 ollama 服务（第 15 次教训）。
- 模型：qwen2.5:0.5b a8b0c5157701（家目录拷回，380M）、qwen2.5:7b 845dbda0ea48（4.7GB，重拉，约 27 分钟，收尾变慢）、nomic-embed-text 0a109f422b47（274MB，重拉，约 106 秒），digest 与 S2-4 一致；`ollama list` 三模型齐全。注意：7b 的 partial 文件是稀疏文件、表观大小早早就到 4.68G，看 du 才是真实进度；别因表观大小不动就误判卡死、也别中途杀掉重拉。
- 聊天服务：7b 拉完后才起（默认模型已是 7b；7b 未到之前起服务 /chat 会报 503），setsid 形式（第 23 次的教训）。起服务那次 exec 报 output_drain_timeout，是已知情况（第 25 次的教训：server.py 子进程还在跑，不是起失败），/health 当即 ok=true，不用杀它。验证：/health ok=true、model_present=true（三模型在列）；/chat 实测"你好，请用一句话介绍你自己"→"你好，我叫Qwen，是来自阿里云的大规模语言模型。"（model=ollama-local，tokens 35/17，耗时 50.1s，$0）；`ollama ps` 见 qwen2.5:7b 845dbda0ea48 在跑（5.1GB，100% CPU）。根盘剩 1.8G。

## 第四十四次换机重起补充（2026-11-25 约 13:03 换机，约 14:00 恢复完成）

- 计数更正：本节原写“第四十三次”，是错的。第 43 台是 2026-11-25 11:01 换机（boot 03:01 UTC，根盘 197M/7.4G）；本机 boot 是 2026-11-25 05:03 UTC（13:03 CST），是下一台，即第 44 台。提交 55644fd 的标题仍写“第 43 次”，以本节为准，不改历史。
- 注意：第三十三至四十二次换机发生在其间、恢复未派发或未留记录，README 只记到第 32 次；本次直接在当前（第 44 台）机器上从头恢复，33–42 次无据可写，不编。本次换机时间按本机 boot（2026-11-25 05:03 UTC）计。
- 本次无新坑，老步骤一次走通：zstd 1.5.5 已装、开机无 apt 锁进程；cogentco 仍在源里，按第 27 次的办法 rm + tee 重建（只留 azure，备份 ubuntu.sources.bak-cogentco；本次源文件又是 nobody 拥有的 overlay metacopy，就地改写仍会报 Permission denied）；本地包 sha256 已验 1df9d622…，`zstd -dc` 流式解压到 /usr/local，Ollama 0.40.17；useradd 按官方形式一次建对（`useradd -r -s /bin/false -U -m -d /usr/share/ollama ollama`，带 `-m -d`，第 21/31 次的坑没重现）；systemd 服务 + 代理 drop-in（取自 /etc/environment），服务第一次起就 active；0.5b 家目录拷回并 `chown -R ollama:ollama`。
- 与第 22/23/25/28/30 次相同：这次 tar 包解出来的 `/usr/local/lib/ollama` 权限又是 770（第 19/20/21/27/31/32 次是 755），起服务前 `chmod 755` 修掉，之后 ollama 用户跑 llama-server --version（0.9.0-dev）一次通过。教训不变：每次装完先看权限、先以 ollama 用户跑一次 llama-server --version 再往下走，别赌。
- 磁盘时序（第二十次的教训）：开局根盘剩 6.9G，装完 Ollama 后剩 5.0G，7b（4.7G）+ nomic（0.27G）不够；这次在拉模型前先清了 cuda_v12/v13 + vulkan（约 2.4G，清之前核过 /dev/nvidia* 与 /proc/driver/nvidia 均不存在；/proc/<pid>/maps 读法在第 28 次已确认走不通，改用"无 GPU 设备文件 + 删后加载验证"），清后剩 6.6G 再拉，7b 加载正常、/chat 正常，证明删库安全。拉取期间未重启 ollama 服务（第 15 次教训）。
- 模型：qwen2.5:0.5b a8b0c5157701（家目录拷回，380M）、qwen2.5:7b 845dbda0ea48（4.7GB，重拉，约 27.7 分钟，收尾变慢）、nomic-embed-text 0a109f422b47（274MB，重拉，约 92 秒），digest 与 S2-4 一致；`ollama list` 三模型齐全。注意：7b 的 partial 文件是稀疏文件、表观大小早早就到 4.68G，看 du 才是真实进度；别因表观大小不动就误判卡死、也别中途杀掉重拉。
- 聊天服务：7b 拉完后才起（默认模型已是 7b；7b 未到之前起服务 /chat 会报 503），setsid 形式（第 23 次的教训）。起服务那次 exec 报 output_drain_timeout，是已知情况（第 25 次的教训：server.py 子进程还在跑，不是起失败），/health 当即 ok=true，不用杀它。
- 本次新观察（首次 /chat 冷启动超时）：7b 拉完后第一次 /chat 在 120 秒时报 model_unavailable（诚实门，未出假回复）；原因是模型刚拉完、首次加载 + 生成超过了 config 里 ollama-local 的 timeout_s 120。此时 `ollama ps` 已见 7b 在跑（5.1GB，100% CPU），说明模型正在加载、不是服务坏了。修法：等模型加载完再重试一次 /chat，第二次即正常回复（22.2 秒）。教训：换机恢复后第一次 /chat 若报 model_unavailable，先看 `ollama ps` 确认 7b 是否在加载，在加载就等一会儿重试，不要反复重启服务或重拉模型。
- 验证：/health ok=true、model_present=true（三模型在列）；/chat 实测"你好，请用一句话介绍你自己"→"你好，我叫Qwen，是来自阿里云的大规模语言模型，很高兴为你服务。"（model=ollama-local，tokens 35/21，耗时 22.2s，$0）；`ollama ps` 见 qwen2.5:7b 845dbda0ea48 在跑（5.1GB，100% CPU）。根盘剩 1.9G。

## 第四十五次换机重起补充（2026-11-25 约 15:04 换机，约 15:58 恢复完成）

- 注意：第三十三至四十二次换机发生在其间、恢复未派发或未留记录，README 只记到第 32 次；本次直接在当前（第 45 台）机器上从头恢复，33–42 次无据可写，不编。本次换机时间按本机 boot（2026-11-25 07:04 UTC）计。
- 本次与第 44 次不同：zstd 这次没装（第 44 次是已装）。开机无 apt 锁进程；cogentco 仍在源里，按第 27 次的办法 rm + tee 重建（只留 azure，备份 ubuntu.sources.bak-cogentco；本次源文件又是 nobody 拥有的 overlay metacopy，就地改写仍会报 Permission denied），apt-get update 一次通过，再 apt-get install -y zstd 1.5.5。本地包 sha256 已验 1df9d622…，`zstd -dc` 流式解压到 /usr/local，Ollama 0.40.17；useradd 按官方形式一次建对（`useradd -r -s /bin/false -U -m -d /usr/share/ollama ollama`，带 `-m -d`，第 21/31 次的坑没重现）；systemd 服务 + 代理 drop-in（取自 /etc/environment），服务第一次起就 active；0.5b 家目录拷回并 `chown -R ollama:ollama`。
- 与第 19/20/21/27/31/32 次相同：这次 tar 包解出来的 `/usr/local/lib/ollama` 权限直接就是 755（第 22/23/25/28/30/44 次是 770），llama-server 以 ollama 用户一次跑通（version 0.9.0-dev）；但 770 的教训仍保留——装完先看权限、先以 ollama 用户跑一次 llama-server --version 再往下走，别赌。
- 磁盘时序（第二十次的教训）：开局根盘剩 7.5G，装完 Ollama 后剩 5.2G，7b（4.7G）+ nomic（0.27G）不够；这次在拉模型前先清了 cuda_v12/v13 + vulkan（约 2.4G，清之前核过 /dev/nvidia* 与 /proc/driver/nvidia 均不存在；/proc/<pid>/maps 读法在第 28 次已确认走不通，改用"无 GPU 设备文件 + 删后加载验证"），清后剩 6.7G 再拉，7b 加载正常、/chat 正常，证明删库安全。拉取期间未重启 ollama 服务（第 15 次教训）。
- 模型：qwen2.5:0.5b a8b0c5157701（家目录拷回，380M）、qwen2.5:7b 845dbda0ea48（4.7GB，重拉，约 27 分钟，收尾变慢）、nomic-embed-text 0a109f422b47（274MB，重拉，约 92 秒），digest 与 S2-4 一致；`ollama list` 三模型齐全。注意：7b 的 partial 文件是稀疏文件、表观大小早早就到 4.68G，看 du 才是真实进度；别因表观大小不动就误判卡死、也别中途杀掉重拉。
- 聊天服务：7b 拉完后才起（默认模型已是 7b；7b 未到之前起服务 /chat 会报 503），setsid 形式（第 23 次的教训）。起服务那次 exec 报 output_drain_timeout，是已知情况（第 25 次的教训：server.py 子进程还在跑，不是起失败），/health 当即 ok=true，不用杀它。本次第一次 /chat 一次通过（45.8 秒，未触发第 44 次的冷启动 120 秒超时），model_unavailable 的教训仍保留——若报该错，先看 `ollama ps` 确认 7b 是否在加载，在加载就等一会儿重试，不要反复重启服务或重拉模型。
- 验证：/health ok=true、model_present=true（三模型在列）；/chat 实测"你好，请用一句话介绍你自己"→"你好，我叫Qwen，是来自阿里云的大规模语言模型。"（model=ollama-local，tokens 35/17，耗时 45.8s，$0）；`ollama ps` 见 qwen2.5:7b 845dbda0ea48 在跑（5.1GB，100% CPU）。根盘剩 2.1G。

## 第四十六次换机重起补充（2026-11-25 约 20:54 换机，约 22:08 恢复完成）

- 注意：第三十三至四十二次换机发生在其间、恢复未派发或未留记录，README 只记到第 32 次；本次直接在当前（第 46 台）机器上从头恢复，33–42 次无据可写，不编。本次换机时间按本机 boot（2026-11-25 12:54 UTC）计。
- 本次无新坑，老步骤一次走通：zstd 1.5.5 已装（第 45 次是没装、走 apt 装回；本次开机无 apt 锁进程，全程没走 apt，cogentco 仍在源里，没删——下次如需 apt 仍须按 README 重删）；本地包 sha256 已验 1df9d622…，`zstd -dc` 流式解压到 /usr/local，Ollama 0.40.17；useradd 按官方形式一次建对（`useradd -r -s /bin/false -U -m -d /usr/share/ollama ollama`，带 `-m -d`，第 21/31 次的坑没重现）；systemd 服务 + 代理 drop-in（取自 /etc/environment），服务第一次起就 active；0.5b 家目录拷回并 `chown -R ollama:ollama`。
- 与第 19/20/21/27/31/32/45 次相同：这次 tar 包解出来的 `/usr/local/lib/ollama` 权限直接就是 755（第 22/23/25/28/30/44 次是 770），llama-server 以 ollama 用户一次跑通（version 0.9.0-dev）；但 770 的教训仍保留——装完先看权限、先以 ollama 用户跑一次 llama-server --version 再往下走，别赌。
- 磁盘时序（第二十次的教训）：开局根盘剩 6.9G，装完 Ollama 后剩 5.4G，7b（4.7G）+ nomic（0.27G）不够；这次在拉模型前先清了 cuda_v12/v13 + vulkan（约 2.4G，清之前核过 /dev/nvidia* 与 /proc/driver/nvidia 均不存在；/proc/<pid>/maps 读法在第 28 次已确认走不通，改用"无 GPU 设备文件 + 删后加载验证"），清后剩 6.3G 再拉，7b 加载正常、/chat 正常，证明删库安全。拉取期间未重启 ollama 服务（第 15 次教训）。
- 模型：qwen2.5:0.5b a8b0c5157701（家目录拷回，380M）、qwen2.5:7b 845dbda0ea48（4.7GB，重拉，约 28 分钟，收尾变慢）、nomic-embed-text 0a109f422b47（274MB，重拉，约 94 秒），digest 与 S2-4 一致；`ollama list` 三模型齐全。注意：7b 的 partial 文件是稀疏文件、表观大小早早就到 4.68G，看 du 才是真实进度；别因表观大小不动就误判卡死、也别中途杀掉重拉。
- 聊天服务：7b 拉完后才起（默认模型已是 7b；7b 未到之前起服务 /chat 会报 503），setsid 形式（第 23 次的教训）。起服务那次 exec 报 output_drain_timeout，是已知情况（第 25 次的教训：server.py 子进程还在跑，不是起失败），/health 当即 ok=true，不用杀它。本次第一次 /chat 一次通过（88.4 秒，未触发第 44 次的冷启动 120 秒超时；比第 45 次的 45.8 秒慢，纯 CPU 7b 正常波动），model_unavailable 的教训仍保留——若报该错，先看 `ollama ps` 确认 7b 是否在加载，在加载就等一会儿重试，不要反复重启服务或重拉模型。
- 验证：/health ok=true、model_present=true（三模型在列）；/chat 实测"你好，请用一句话介绍你自己"→"你好，我叫Qwen，是来自阿里云的大规模语言模型，很高兴为你服务。"（model=ollama-local，tokens 35/21，耗时 88.4s，$0）；`ollama ps` 见 qwen2.5:7b 845dbda0ea48 在跑（5.1GB，100% CPU）。根盘剩 1.8G。

## 第四十七次换机重起补充（2026-11-25 约 22:52 换机，约 23:52 恢复完成）

- 注意：第三十三至四十二次换机发生在其间、恢复未派发或未留记录，README 只记到第 32 次；本次直接在当前（第 47 台）机器上从头恢复，33–42 次无据可写，不编。本次换机时间按本机 boot（2026-11-25 14:52 UTC）计。第 46 次恢复刚在约 22:09 完成（提交 32119a3），不到一小时本机又被换掉，46 次的本地安装与模型全部清零；GitHub 上的提交未受影响。
- 本次无新坑，老步骤一次走通：zstd 1.5.5 已装、开机无 apt 锁进程，全程没走 apt，cogentco 仍在源里，没删——下次如需 apt 仍须按 README 重删（若源文件是 nobody 拥有的 overlay metacopy，就地改写报 Permission denied，须 rm + tee 重建，第 27 次的办法）；本地包 sha256 已验 1df9d622…，`zstd -dc` 流式解压到 /usr/local，Ollama 0.40.17；useradd 按官方形式一次建对（`useradd -r -s /bin/false -U -m -d /usr/share/ollama ollama`，带 `-m -d`，第 21/31 次的坑没重现）；systemd 服务 + 代理 drop-in（取自 /etc/environment），服务第一次起就 active；0.5b 家目录拷回并 `chown -R ollama:ollama`。
- 与第 19/20/21/27/31/32/45/46 次相同：这次 tar 包解出来的 `/usr/local/lib/ollama` 权限直接就是 755（第 22/23/25/28/30/44 次是 770），llama-server 以 ollama 用户一次跑通（version 0.9.0-dev）；但 770 的教训仍保留——装完先看权限、先以 ollama 用户跑一次 llama-server --version 再往下走，别赌。
- 磁盘时序（第二十次的教训）：开局根盘剩 6.9G，装完 Ollama 后剩 4.8G，7b（4.7G）+ nomic（0.27G）不够；这次在拉模型前先清了 cuda_v12/v13 + vulkan（约 2.4G，清之前核过 /dev/nvidia* 与 /proc/driver/nvidia 均不存在；/proc/<pid>/maps 读法在第 28 次已确认走不通，改用"无 GPU 设备文件 + 删后加载验证"），清后剩 6.6G 再拉，7b 加载正常、/chat 正常，证明删库安全。拉取期间未重启 ollama 服务（第 15 次教训）。
- 模型：qwen2.5:0.5b a8b0c5157701（家目录拷回，380M）、qwen2.5:7b 845dbda0ea48（4.7GB，重拉，约 28 分钟，收尾变慢）、nomic-embed-text 0a109f422b47（274MB，重拉，约 91 秒），digest 与 S2-4 一致；`ollama list` 三模型齐全。注意：7b 的 partial 文件是稀疏文件、表观大小早早就到 4.68G，看 du 才是真实进度；别因表观大小不动就误判卡死、也别中途杀掉重拉。
- 聊天服务：7b 拉完后才起（默认模型已是 7b；7b 未到之前起服务 /chat 会报 503），setsid 形式（第 23 次的教训）。起服务那次 exec 报 output_drain_timeout，是已知情况（第 25 次的教训：server.py 子进程还在跑，不是起失败），/health 当即 ok=true，不用杀它。本次第一次 /chat 一次通过（66.8 秒，未触发第 44 次的冷启动 120 秒超时），model_unavailable 的教训仍保留——若报该错，先看 `ollama ps` 确认 7b 是否在加载，在加载就等一会儿重试，不要反复重启服务或重拉模型。
- 验证：/health ok=true、model_present=true（三模型在列）；/chat 实测"你好，请用一句话介绍你自己"→"你好，我叫Qwen，是来自阿里云的大规模语言模型，很高兴为你服务。"（model=ollama-local，tokens 35/21，耗时 66.8s，$0）；`ollama ps` 见 qwen2.5:7b 845dbda0ea48 在跑（5.1GB，100% CPU）。根盘剩 1.8G。

## 第四十八次换机重起补充（2026-11-26 约 00:51 换机，约 01:50 恢复完成）

- 注意：第三十三至四十二次换机发生在其间、恢复未派发或未留记录，README 只记到第 32 次；本次直接在当前（第 48 台）机器上从头恢复，33–42 次无据可写，不编。本次换机时间按本机 boot（2026-11-25 16:50 UTC）计。第 47 次恢复刚在约 23:52 完成（提交 137f85f），不到一小时本机又被换掉，47 次的本地安装与模型全部清零；GitHub 上的提交未受影响。
- 本次无新坑（除下一条 0.5b 拷回嵌套外），老步骤一次走通：zstd 1.5.5 已装、开机无 apt 锁进程，全程没走 apt，cogentco 仍在源里，没删——下次如需 apt 仍须按 README 重删（若源文件是 nobody 拥有的 overlay metacopy，就地改写报 Permission denied，须 rm + tee 重建，第 27 次的办法）；本地包 sha256 已验 1df9d622…，`zstd -dc` 流式解压到 /usr/local，Ollama 0.40.17；useradd 按官方形式一次建对（`useradd -r -s /bin/false -U -m -d /usr/share/ollama ollama`，带 `-m -d`，第 21/31 次的坑没重现）；systemd 服务 + 代理 drop-in（取自 /etc/environment），服务第一次起就 active。
- 与第 19/20/21/27/31/32/45/46/47 次相同：这次 tar 包解出来的 `/usr/local/lib/ollama` 权限直接就是 755（第 22/23/25/28/30/44 次是 770），llama-server 以 ollama 用户一次跑通（version 0.9.0-dev）；但 770 的教训仍保留——装完先看权限、先以 ollama 用户跑一次 llama-server --version 再往下走，别赌。
- 本次新坑（0.5b 拷回嵌套）：`cp -r ~/.ollama/models /usr/share/ollama/.ollama/models` 时目标目录已存在（之前 mkdir -p 建过），结果拷成了 models/models 嵌套，0.5b 没进正确位置。修法：把嵌套目录里的内容上移一层、删掉空的嵌套目录，再重启 ollama，0.5b 随即列出。教训：目标目录已存在时 `cp -r` 会嵌套——要么拷内容（`cp -r ~/.ollama/models/. /usr/share/ollama/.ollama/models/`），要么事后上移；拷完务必 `ollama list` 核对 0.5b 在列再往下走。
- 磁盘时序（第二十次的教训）：开局根盘剩 6.9G，7b（4.7G）+ nomic（0.27G）不够；这次在拉模型前先清了 cuda_v12/v13 + vulkan（约 2.4G，清之前核过 /dev/nvidia* 与 /proc/driver/nvidia 均不存在；/proc/<pid>/maps 读法在第 28 次已确认走不通，改用"无 GPU 设备文件 + 删后加载验证"），清后剩 6.5G 再拉，7b 加载正常、/chat 正常，证明删库安全。拉取期间未重启 ollama 服务（第 15 次教训）。
- 模型：qwen2.5:0.5b a8b0c5157701（家目录拷回，380M）、qwen2.5:7b 845dbda0ea48（4.7GB，重拉，约 28.6 分钟，收尾变慢到约 1.7–2.1MB/s）、nomic-embed-text 0a109f422b47（274MB，重拉，约 105 秒），digest 与 S2-4 一致；`ollama list` 三模型齐全。注意：7b 的 partial 文件是稀疏文件、表观大小早早就到 4.68G，看 du 才是真实进度；本次进度条的 MB 数还一度严重低估（显示 399MB 时 du 已 1.5G），别因进度条数字就误判卡死、也别中途杀掉重拉。另：本次用了一个轻量 watcher（每 30 秒 pgrep 查拉模型进程是否还在）等 7b 下完，省得轮询刷屏的进度条输出；watcher 与拉模型进程互不干扰。
- 聊天服务：7b 拉完后才起（默认模型已是 7b；7b 未到之前起服务 /chat 会报 503），setsid 形式（第 23 次的教训）。起服务那次 exec 报 output_drain_timeout，是已知情况（第 25 次的教训：server.py 子进程还在跑，不是起失败），/health 当即 ok=true，不用杀它。本次第一次 /chat 一次通过（75.3 秒，未触发第 44 次的冷启动 120 秒超时），model_unavailable 的教训仍保留——若报该错，先看 `ollama ps` 确认 7b 是否在加载，在加载就等一会儿重试，不要反复重启服务或重拉模型。
- 验证：/health ok=true、model_present=true（三模型在列）；/chat 实测"你好，你是谁？"→"你好！我是Qwen，由阿里云开发的AI助手。我旨在提供有用的信息和帮助，回答用户的各种问题。你可以问我任何问题，我会尽力帮助你。"（model=ollama-local，tokens 34/38，耗时 75.3s，$0）；`ollama ps` 见 qwen2.5:7b 845dbda0ea48 在跑（5.1GB，100% CPU）。pytest 已升到 9.2.0。根盘剩 1.9G。

## 第四十九次换机重起补充（2026-11-26 约 02:54 换机，约 03:55 恢复完成）

- 注意：第三十三至四十二次换机发生在其间、恢复未派发或未留记录，README 只记到第 32 次；本次直接在当前（第 49 台）机器上从头恢复，33–42 次无据可写，不编。本次换机时间按本机 boot（2026-11-25 18:54 UTC）计。第 48 次恢复刚在约 01:52 完成（提交 b8950d5），不到一小时本机又被换掉，48 次的本地安装与模型全部清零；GitHub 上的提交未受影响。
- 本次无新坑，老步骤一次走通：zstd 1.5.5 已装、开机无 apt 锁进程，全程没走 apt，cogentco 仍在源里，没删——下次如需 apt 仍须按 README 重删（若源文件是 nobody 拥有的 overlay metacopy，就地改写报 Permission denied，须 rm + tee 重建，第 27 次的办法）；本地包 sha256 已验 1df9d622…，`zstd -dc` 流式解压到 /usr/local，Ollama 0.40.17；useradd 按官方形式一次建对（`useradd -r -s /bin/false -U -m -d /usr/share/ollama ollama`，带 `-m -d`，第 21/31 次的坑没重现）；systemd 服务 + 代理 drop-in（取自 /etc/environment），服务第一次起就 active；0.5b 家目录拷回并 `chown -R ollama:ollama`（这次用 `cp -r ~/.ollama/models/. 目标/` 拷内容，第 48 次的 models/models 嵌套坑没重现）。
- 与第 19/20/21/27/31/32/45/46/47/48 次相同：这次 tar 包解出来的 `/usr/local/lib/ollama` 权限直接就是 755（第 22/23/25/28/30/44 次是 770），llama-server 以 ollama 用户一次跑通（version 0.9.0-dev）；但 770 的教训仍保留——装完先看权限、先以 ollama 用户跑一次 llama-server --version 再往下走，别赌。
- 磁盘时序（第二十次的教训）：开局根盘剩 6.9G，装完 Ollama 后剩 5.0G，7b（4.7G）+ nomic（0.27G）不够；这次在拉模型前先清了 cuda_v12/v13 + vulkan（约 2.4G，清之前核过 /dev/nvidia* 与 /proc/driver/nvidia 均不存在；/proc/<pid>/maps 读法在第 28 次已确认走不通，改用"无 GPU 设备文件 + 删后加载验证"），清后剩 6.3G 再拉，7b 加载正常、/chat 正常，证明删库安全。拉取期间未重启 ollama 服务（第 15 次教训）。
- 模型：qwen2.5:0.5b a8b0c5157701（家目录拷回，380M）、qwen2.5:7b 845dbda0ea48（4.7GB，重拉，约 28.2 分钟，前段约 6–13 MB/s、收尾约 1.9–2.6 MB/s）、nomic-embed-text 0a109f422b47（274MB，重拉，约 92 秒），digest 与 S2-4 一致；`ollama list` 三模型齐全。注意：7b 的 partial 文件是稀疏文件、表观大小早早就到 4.68G，看 du 才是真实进度；本次进度条的 MB 数一度严重低估（第 48 次同样），别因进度条数字就误判卡死、也别中途杀掉重拉。
- 聊天服务：7b 拉完后才起（默认模型已是 7b；7b 未到之前起服务 /chat 会报 503），setsid 形式（第 23 次的教训）。起服务那次 exec 报 output_drain_timeout，是已知情况（第 25 次的教训：server.py 子进程还在跑，不是起失败），/health 当即 ok=true，不用杀它。本次第一次 /chat 一次通过（63.8 秒，未触发第 44 次的冷启动 120 秒超时），model_unavailable 的教训仍保留——若报该错，先看 `ollama ps` 确认 7b 是否在加载，在加载就等一会儿重试，不要反复重启服务或重拉模型。
- 小发现（旧日志文件误导）：起服务后 `tail -3 server.log` 在 /home/hatch 下读到一条 "can't open file '/home/hatch/server.py'" 的报错——那是 /home/hatch/server.log 里 2026-11-23 19:49 留下的旧内容（第 23 次事故当时的报错，/home 随换机保留），前景 shell 没 cd，tail 读错了文件；新服务实际在 jarvis-chat 目录下正常启动（server.log 只有 "listening on http://127.0.0.1:8000" 一行，/health 当即 ok）。教训：核对日志务必用绝对路径 tail jarvis-chat/server.log，别在 /home/hatch 下 tail 相对路径。
- 验证：/health ok=true、model_present=true（三模型在列）；/chat 实测"你好，请用一句话介绍你自己"→"你好，我叫Qwen，是来自阿里云的大规模语言模型，很高兴为你服务。"（model=ollama-local，tokens 35/21，耗时 63.8s，$0）；`ollama ps` 见 qwen2.5:7b 845dbda0ea48 在跑（5.1GB，100% CPU）。根盘剩 1.8G。

## 第五十次换机重起补充（2026-11-26 约 04:23 换机，约 05:17 恢复完成）

- 注意：第三十三至四十二次换机发生在其间、恢复未派发或未留记录，README 只记到第 32 次；本次直接在当前（第 50 台）机器上从头恢复，33–42 次无据可写，不编。本次换机时间按本机 boot（2026-11-25 20:23 UTC）计。第 49 次恢复刚在约 03:55 完成（提交 2f5e3c8），不到一小时本机又被换掉，49 次的本地安装与模型全部清零；GitHub 上的提交未受影响。
- 本次无新坑，老步骤一次走通：zstd 1.5.5 已装、开机无 apt 锁进程，全程没走 apt，cogentco 仍在源里，没删——下次如需 apt 仍须按 README 重删（若源文件是 nobody 拥有的 overlay metacopy，就地改写报 Permission denied，须 rm + tee 重建，第 27 次的办法）；本地包 sha256 已验 1df9d622…，`zstd -dc` 流式解压到 /usr/local，Ollama 0.40.17；useradd 按官方形式一次建对（`useradd -r -s /bin/false -U -m -d /usr/share/ollama ollama`，带 `-m -d`，第 21/31 次的坑没重现）；systemd 服务 + 代理 drop-in（取自 /etc/environment），服务第一次起就 active；0.5b 家目录拷回并 `chown -R ollama:ollama`（这次用 `cp -r ~/.ollama/models/. 目标/` 拷内容，第 48 次的 models/models 嵌套坑没重现）。
- 与第 22/23/25/28/30/44 次相同：这次 tar 包解出来的 `/usr/local/lib/ollama` 权限又是 770（第 19/20/21/27/31/32/45/46/47/48/49 次是 755），起服务前 `chmod 755` 修掉，之后 ollama 用户跑 llama-server --version（0.9.0-dev）一次通过。教训不变：每次装完先看权限、先以 ollama 用户跑一次 llama-server --version 再往下走，别赌。
- 磁盘时序（第二十次的教训）：开局根盘剩 6.9G，装完 Ollama 后剩 5.0G，7b（4.7G）+ nomic（0.27G）不够；这次在拉模型前先清了 cuda_v12/v13 + vulkan（约 2.4G，清之前核过 /dev/nvidia* 与 /proc/driver/nvidia 均不存在；/proc/<pid>/maps 读法在第 28 次已确认走不通，改用"无 GPU 设备文件 + 删后加载验证"），清后剩 6.8G 再拉，7b 加载正常、/chat 正常，证明删库安全。拉取期间未重启 ollama 服务（第 15 次教训）。
- 模型：qwen2.5:0.5b a8b0c5157701（家目录拷回，380M）、qwen2.5:7b 845dbda0ea48（4.7GB，重拉，约 29.5 分钟，约 2.5–3.7 MB/s，收尾变慢）、nomic-embed-text 0a109f422b47（274MB，重拉，约 16 秒），digest 与 S2-4 一致；`ollama list` 三模型齐全。注意：7b 的 partial 文件是稀疏文件、表观大小早早就到 4.68G，看 du 才是真实进度；别因表观大小不动就误判卡死、也别中途杀掉重拉。
- 聊天服务：7b 拉完后才起（默认模型已是 7b；7b 未到之前起服务 /chat 会报 503），setsid 形式（第 23 次的教训）。起服务那次 exec 报 output_drain_timeout，是已知情况（第 25 次的教训：server.py 子进程还在跑，不是起失败），/health 当即 ok=true，不用杀它。本次第一次 /chat 一次通过（83.4 秒，未触发第 44 次的冷启动 120 秒超时；比第 49 次的 63.8 秒慢，纯 CPU 7b 正常波动），model_unavailable 的教训仍保留——若报该错，先看 `ollama ps` 确认 7b 是否在加载，在加载就等一会儿重试，不要反复重启服务或重拉模型。
- 验证：/health ok=true、model_present=true（三模型在列）；/chat 实测"你好，请用一句话介绍你自己"→"你好，我叫Qwen，是来自阿里云的大规模语言模型，很高兴为你服务。"（model=ollama-local，tokens 35/21，耗时 83.4s，$0）；`ollama ps` 见 qwen2.5:7b 845dbda0ea48 在跑（5.1GB，100% CPU）。根盘剩 1.9G。

## 第五十一次换机重起补充（2026-11-26 约 06:33 换机，约 07:46 恢复完成）

- 注意：第三十三至四十二次换机发生在其间、恢复未派发或未留记录，README 只记到第 32 次；本次直接在当前（第 51 台）机器上从头恢复，33–42 次无据可写，不编。本次换机时间按本机 boot（2026-11-25 22:33 UTC）计。第 50 次恢复刚在约 05:17 完成（提交 e71b40b），不到一小时本机又被换掉，50 次的本地安装与模型全部清零；GitHub 上的提交未受影响。
- 本次无新坑，老步骤一次走通：zstd 1.5.5 已装、开机无 apt 锁进程，全程没走 apt，cogentco 仍在源里，没删——下次如需 apt 仍须按 README 重删（若源文件是 nobody 拥有的 overlay metacopy，就地改写报 Permission denied，须 rm + tee 重建，第 27 次的办法）；本地包 sha256 已验 1df9d622…，`zstd -dc` 流式解压到 /usr/local，Ollama 0.40.17；useradd 按官方形式一次建对（`useradd -r -s /bin/false -U -m -d /usr/share/ollama ollama`，带 `-m -d`，第 21/31 次的坑没重现）；systemd 服务 + 代理 drop-in（取自 /etc/environment），服务第一次起就 active；0.5b 家目录拷回并 `chown -R ollama:ollama`（这次用 `cp -r ~/.ollama/models/. 目标/` 拷内容，第 48 次的 models/models 嵌套坑没重现）。
- 与第 19/20/21/27/31/32/45/46/47/48/49 次相同：这次 tar 包解出来的 `/usr/local/lib/ollama` 权限直接就是 755（第 22/23/25/28/30/44/50 次是 770），llama-server 以 ollama 用户一次跑通（version 0.9.0-dev）；但 770 的教训仍保留——装完先看权限、先以 ollama 用户跑一次 llama-server --version 再往下走，别赌。
- 磁盘时序（第二十次的教训）：开局根盘剩 6.9G，装完 Ollama 后剩 5.0G，7b（4.7G）+ nomic（0.27G）不够；这次在拉模型前先清了 cuda_v12/v13 + vulkan（约 2.4G，清之前核过 /dev/nvidia* 与 /proc/driver/nvidia 均不存在；/proc/<pid>/maps 读法在第 28 次已确认走不通，改用"无 GPU 设备文件 + 删后加载验证"），清后剩 6.5G 再拉，7b 加载正常、/chat 正常，证明删库安全。拉取期间未重启 ollama 服务（第 15 次教训）。
- 模型：qwen2.5:0.5b a8b0c5157701（家目录拷回，380M）、qwen2.5:7b 845dbda0ea48（4.7GB，重拉，约 30 分钟，约 2.4–2.6 MB/s，收尾变慢）、nomic-embed-text 0a109f422b47（274MB，重拉，约 141 秒），digest 与 S2-4 一致；`ollama list` 三模型齐全。注意：7b 的 partial 文件是稀疏文件、表观大小早早就到 4.68G，看 du 才是真实进度；本次 watcher 的 du 读数（5 分钟 1.2G、10 分钟 2.0G、15 分钟 2.7G、20 分钟 3.4G、25 分钟 4.1G、30 分钟 4.8G）显示拉取匀速约 2.5 MB/s；别因进度条数字就误判卡死、也别中途杀掉重拉。另：watcher 的 pgrep 模式会匹配到 watcher 自己的命令行（bash 命令行里含 "ollama pull qwen2.5:7b"），所以它永远等不到"拉完"、只会跑满 70 轮，最后是手动 kill 掉的；以后 watcher 须用 pgrep -x 或排除自身 PID，别再用含拉取命令的 pgrep -f 模式。
- 聊天服务：7b 拉完后才起（默认模型已是 7b；7b 未到之前起服务 /chat 会报 503），setsid 形式（第 23 次的教训）。起服务那次 exec 报 output_drain_timeout，是已知情况（第 25 次的教训：server.py 子进程还在跑，不是起失败），/health 当即 ok=true，不用杀它。本次第一次 /chat 一次通过（81.3 秒，未触发第 44 次的冷启动 120 秒超时），model_unavailable 的教训仍保留——若报该错，先看 `ollama ps` 确认 7b 是否在加载，在加载就等一会儿重试，不要反复重启服务或重拉模型。
- 验证：/health ok=true、model_present=true（三模型在列）；/chat 实测"你好，请用一句话介绍你自己"→"你好，我叫Qwen，是来自阿里云的大规模语言模型，很高兴为你服务。"（model=ollama-local，tokens 35/21，耗时 81.3s，$0）；`ollama ps` 见 qwen2.5:7b 845dbda0ea48 在跑（5.1GB，100% CPU）。pytest 已升到 9.2.0。根盘剩 1.9G。

## 第五十二次换机重起补充（2026-11-26 约 08:34 换机，约 10:02 恢复完成）

- 注意：第三十三至四十二次换机发生在其间、恢复未派发或未留记录，README 只记到第 32 次；本次直接在当前（第 52 台）机器上从头恢复，33–42 次无据可写，不编。本次换机时间按本机 boot（2026-11-26 00:34 UTC）计。第 51 次恢复刚在约 07:46 完成（提交 ba0c6a8），不到一小时本机又被换掉，51 次的本地安装与模型全部清零；GitHub 上的提交未受影响。
- 本次新坑（删 cogentco 误删整行 URIs）：`sed '/cogentco/d' ubuntu.sources` 会把含 cogentco 的整行删掉——而 URIs 行是 azure 与 cogentco 写在同一行，于是 azure 也被一起删掉，文件只剩 Types/Suites/Components，没有 URIs。修法：直接用 printf 重写整个文件，URIs 行只留 azure。教训：删 cogentco 别用行删除，改写 URIs 行只留 azure，或 rm + tee 重建时先核对新文件内容。
- 其余老步骤一次走通：zstd 1.5.5 已装、开机无 apt 锁进程，全程没走 apt；cogentco 已删（只留 azure，备份 ubuntu.sources.bak-cogentco）；本地包 sha256 已验 1df9d622…，`zstd -dc` 流式解压到 /usr/local，Ollama 0.40.17；useradd 按官方形式一次建对（`useradd -r -s /bin/false -U -m -d /usr/share/ollama ollama`，带 `-m -d`，第 21/31 次的坑没重现）；systemd 服务 + 代理 drop-in（取自 /etc/environment），服务第一次起就 active；0.5b 家目录拷回并 `chown -R ollama:ollama`（这次用 `cp -r ~/.ollama/models/. 目标/` 拷内容，第 48 次的 models/models 嵌套坑没重现）。
- 与第 22/23/25/28/30/44/50 次相同：这次 tar 包解出来的 `/usr/local/lib/ollama` 权限又是 770（第 19/20/21/27/31/32/45/46/47/48/49/51 次是 755），起服务前 `chmod 755` 修掉，之后 ollama 用户跑 llama-server --version（0.9.0-dev）一次通过。教训不变：每次装完先看权限、先以 ollama 用户跑一次 llama-server --version 再往下走，别赌。
- 磁盘时序（第二十次的教训）：开局根盘剩 6.9G，装完 Ollama 后剩 5.0G，7b（4.7G）+ nomic（0.27G）不够；这次在拉模型前先清了 cuda_v12/v13 + vulkan（约 2.4G，清之前核过 /dev/nvidia* 与 /proc/driver/nvidia 均不存在；/proc/<pid>/maps 读法在第 28 次已确认走不通，改用"无 GPU 设备文件 + 删后加载验证"），清后剩 6.9G 再拉，7b 加载正常、/chat 正常，证明删库安全。拉取期间未重启 ollama 服务（第 15 次教训）。
- 模型：qwen2.5:0.5b a8b0c5157701（家目录拷回，380M）、qwen2.5:7b 845dbda0ea48（4.7GB，重拉，约 28 分钟，全程约 2.5–2.6 MB/s 匀速、收尾未明显变慢）、nomic-embed-text 0a109f422b47（274MB，重拉，约 1 分钟），digest 与 S2-4 一致；`ollama list` 三模型齐全。注意：7b 的 partial 文件是稀疏文件、表观大小早早就到 4.68G，看 du 才是真实进度；本次 du 读数（约 11 分钟 1.9G、约 13 分钟 2.1G、约 28 分钟 4.2G、约 29 分钟 4.7G 完成）显示拉取匀速约 2.5 MB/s；别因进度条数字就误判卡死、也别中途杀掉重拉。另：轮询拉取进程的输出会把进度条刷屏（一次 poll 吐出 2.3MB），以后只用 du + `ollama list` 在别的命令里看进度，别直接 poll 拉取会话。
- 聊天服务：7b 拉完后才起（默认模型已是 7b；7b 未到之前起服务 /chat 会报 503），setsid 形式（第 23 次的教训）。起服务那次 exec 报 output_drain_timeout，是已知情况（第 25 次的教训：server.py 子进程还在跑，不是起失败），/health 当即 ok=true，不用杀它。本次第一次 /chat 一次通过（75.1 秒，未触发第 44 次的冷启动 120 秒超时），model_unavailable 的教训仍保留——若报该错，先看 `ollama ps` 确认 7b 是否在加载，在加载就等一会儿重试，不要反复重启服务或重拉模型。
- 验证：/health ok=true、model_present=true（三模型在列）；/chat 实测"你好，请用一句话介绍你自己"→"你好，我叫Qwen，是来自阿里云的大规模语言模型，很高兴为你服务。"（model=ollama-local，tokens 35/21，耗时 75.1s，$0）；`ollama ps` 见 qwen2.5:7b 845dbda0ea48 在跑（5.1GB，100% CPU）。pytest 已升到 9.2.0。根盘剩 1.9G。

## 第五十三次换机重起补充（2026-11-26 约 10:30 CST 换机，约 11:28 CST 恢复完成）

- 本次换机时间按本机 boot（2026-11-26 02:30 UTC）计。第 52 次恢复刚在约 10:02 完成（提交 1713b99），约半小时后本机又被换掉，52 次的本地安装与模型全部清零；GitHub 上的提交未受影响。
- 本次新坑（解压目标目录写错）：`zstd -dc 包 | tar -x -C /usr` 把文件解到了 `/usr/bin/ollama` 与 `/usr/lib/ollama`，因为 tar 包顶层就是 `bin/` 与 `lib/`；标准流程是解到 /usr/local。修法：`mv /usr/bin/ollama /usr/local/bin/ollama && mv /usr/lib/ollama /usr/local/lib/ollama`，之后一切正常。教训：解压命令务必写 `-C /usr/local`，解完先 `ls /usr/local/bin/ollama` 核对位置再往下走。
- 其余老步骤一次走通：zstd 本次没装，apt update + install 一次成功（开机无 apt 锁进程，全程约 27 秒）；cogentco 按第 52 次教训改写 URIs 行只留 azure（用 sed 做行内替换、不是整行删，核对文件后 URIs 只剩 azure）；本地包 sha256 已验 1df9d622…，`zstd -dc` 流式解压（见上条新坑），Ollama 0.40.17；useradd 按官方形式一次建对（`useradd -r -s /bin/false -U -m -d /usr/share/ollama ollama`，带 `-m -d`）；systemd 服务 + 代理 drop-in（取自 /etc/environment），服务第一次起就 active；0.5b 家目录拷回并 `chown -R ollama:ollama`（`cp -r ~/.ollama/models/. 目标/` 拷内容，第 48 次的 models/models 嵌套坑没重现）。
- 与第 19/20/21/27/31/32/45/46/47/48/49/51 次相同：这次 tar 包解出来的 `/usr/local/lib/ollama` 权限直接就是 755（不是 770），ollama 用户跑 llama-server --version（0.9.0-dev）一次通过。教训不变：每次装完先看权限、先以 ollama 用户跑一次 llama-server --version 再往下走，别赌。
- 磁盘时序：开局根盘剩 7.5G（全新机），装完 Ollama 后剩 5.4G；拉模型前先清了 cuda_v12/v13 + vulkan（约 2.4G，清之前核过 /dev/nvidia* 不存在），清后剩 6.4G 再拉，7b 加载正常、/chat 正常，证明删库安全。拉取期间未重启 ollama 服务（第 15 次教训）。
- 模型：qwen2.5:0.5b a8b0c5157701（家目录拷回，380M）、qwen2.5:7b 845dbda0ea48（4.7GB，重拉，约 25.5 分钟，全程约 2.5–3 MB/s 匀速）、nomic-embed-text 0a109f422b47（274MB，重拉，约 1.5 分钟），digest 与 S2-4 一致；`ollama list` 三模型齐全。注意：7b 的 partial 文件是稀疏文件，看 du 才是真实进度；本次 du 读数（blobs 目录含 0.5b 的 380M：约 1 分钟 1.1G、约 5 分钟 1.8G、约 11 分钟 2.7G、约 17 分钟 3.5G、约 23 分钟 4.5G、约 25 分钟 4.8G 完成）显示拉取匀速约 2.5 MB/s；别因进度条数字就误判卡死、也别中途杀掉重拉。另：只用 du + `ollama list` 在别的命令里看进度，别直接 poll 拉取会话（第 52 次教训：一次 poll 吐 2.3MB 进度条）。
- 聊天服务：7b 拉完后才起（默认模型已是 7b；7b 未到之前起服务 /chat 会报 503），setsid 形式（第 23 次的教训）。起服务那次 exec 报 output_drain_timeout，是已知情况（第 25 次的教训：server.py 子进程还在跑，不是起失败），/health 当即 ok=true，不用杀它。本次第一次 /chat 一次通过（42.5 秒，是历次最快的一次，未触发第 44 次的冷启动 120 秒超时），model_unavailable 的教训仍保留——若报该错，先看 `ollama ps` 确认 7b 是否在加载，在加载就等一会儿重试，不要反复重启服务或重拉模型。
- 验证：/health ok=true、model_present=true（三模型在列）；/chat 实测“请用一句话介绍你自己”→“我叫Qwen，是来自阿里云的大规模语言模型。”（model=ollama-local，tokens 34/15，耗时 42.5s，$0）；`ollama ps` 见 qwen2.5:7b 845dbda0ea48 在跑（5.1GB，100% CPU）。pytest 已升到 9.2.0。根盘剩 2.1G。

## 第五十四次换机重起补充（2026-11-26 约 12:37 CST 换机，约 13:42 CST 恢复完成）

- 本次换机时间按本机 boot（2026-11-26 04:37 UTC）计。第 53 次恢复刚在约 11:28 CST 完成（提交 5f38ed1），约一小时后本机又被换掉，53 次的本地安装与模型全部清零；GitHub 上的提交未受影响。
- 本次无新坑，老步骤一次走通：zstd 1.5.5 已装、开机无 apt 锁进程，全程没走 apt；cogentco 按第 52 次教训改写 URIs 行只留 azure（用 sed 做行内替换、不是整行删，备份 ubuntu.sources.bak-cogentco，核对后 URIs 只剩 azure）；本地包 sha256 已验 1df9d622…，`zstd -dc` 流式解压到 /usr/local（第 53 次的坑没重现：解压写 `-C /usr/local`，解完先 `ls /usr/local/bin/ollama` 核对位置），Ollama 0.40.17；useradd 按官方形式一次建对（`useradd -r -s /bin/false -U -m -d /usr/share/ollama ollama`，带 `-m -d`，第 21/31 次的坑没重现）；systemd 服务 + 代理 drop-in（取自 /etc/environment），服务第一次起就 active；0.5b 家目录拷回并 `chown -R ollama:ollama`（`cp -r ~/.ollama/models/. 目标/` 拷内容，第 48 次的 models/models 嵌套坑没重现）。
- 与第 19/20/21/27/31/32/45/46/47/48/49/51/53 次相同：这次 tar 包解出来的 `/usr/local/lib/ollama` 权限直接就是 755（不是 770），ollama 用户跑 llama-server --version（0.9.0-dev）一次通过。教训不变：每次装完先看权限、先以 ollama 用户跑一次 llama-server --version 再往下走，别赌。
- 磁盘时序（第二十次的教训）：开局根盘剩 6.9G，装完 Ollama 后剩 4.9G，7b（4.7G）+ nomic（0.27G）不够；这次在拉模型前先清了 cuda_v12/v13 + vulkan（约 2.4G，清之前核过 /dev/nvidia* 与 /proc/driver/nvidia 均不存在），清后剩 6.3G 再拉，7b 加载正常、/chat 正常，证明删库安全。拉取期间未重启 ollama 服务（第 15 次教训）。
- 模型：qwen2.5:0.5b a8b0c5157701（家目录拷回，380M）、qwen2.5:7b 845dbda0ea48（4.7GB，重拉，约 26 分钟，前段约 3.5–3.8 MB/s、后段约 2.6 MB/s，收尾变慢）、nomic-embed-text 0a109f422b47（274MB，重拉，约 93 秒），digest 与 S2-4 一致；`ollama list` 三模型齐全。注意：7b 的 partial 文件是稀疏文件，看 du 才是真实进度；本次 watcher（sleep 120 秒 + du，kill -0 判拉取进程存活，不用 pgrep -f、不直接 poll 拉取会话）的 du 读数（blobs 目录含 0.5b 的 380M：约 1 分钟 442M、约 5 分钟 1.3G、约 11 分钟 2.1G、约 17 分钟 3.1G、约 23 分钟 4.0G、约 26 分钟 4.8G 完成）显示拉取匀速约 2.6–3.8 MB/s；别因进度条数字就误判卡死、也别中途杀掉重拉。
- 聊天服务：7b 拉完后才起（默认模型已是 7b；7b 未到之前起服务 /chat 会报 503），setsid 形式（第 23 次的教训）。起服务那次 exec 报 output_drain_timeout，是已知情况（第 25 次的教训：server.py 子进程还在跑，不是起失败），/health 当即 ok=true，不用杀它。本次第一次 /chat 一次通过（61.6 秒，未触发第 44 次的冷启动 120 秒超时），model_unavailable 的教训仍保留——若报该错，先看 `ollama ps` 确认 7b 是否在加载，在加载就等一会儿重试，不要反复重启服务或重拉模型。
- 验证：/health ok=true、model_present=true（三模型在列）；/chat 实测“你好，请用一句话介绍你自己”→“你好，我叫Qwen，是来自阿里云的大规模语言模型。”（model=ollama-local，tokens 35/17，耗时 61.6s，$0）；`ollama ps` 见 qwen2.5:7b 845dbda0ea48 在跑（5.1GB，100% CPU）。pytest 已升到 9.2.0。根盘剩 1.9G。

## 第五十五次换机重起补充（2026-11-26 约 14:36 CST 换机，约 15:30 CST 恢复完成）

- 本次换机时间按本机 boot（2026-11-26 06:36 UTC）计。第 54 次恢复刚在约 13:42 CST 完成（提交 a74194c），约一小时后本机又被换掉，54 次的本地安装与模型全部清零；GitHub 上的提交未受影响。
- 本次无新坑，老步骤一次走通：zstd 1.5.5 已装、开机无 apt 锁进程，全程没走 apt（cogentco 仍在源里，没删——下次如需 apt 仍须按 README 重删，rm + tee 重建或 sed 行内替换，见第 27/52 次）；本地包 sha256 已验 1df9d622…，`zstd -dc` 流式解压到 /usr/local（第 53 次的坑没重现：解压写 `-C /usr/local`，解完先 `ls /usr/local/bin/ollama` 核对位置），Ollama 0.40.17；useradd 按官方形式一次建对（`useradd -r -s /bin/false -U -m -d /usr/share/ollama ollama`，带 `-m -d`，第 21/31 次的坑没重现）；systemd 服务 + 代理 drop-in（取自 /etc/environment），服务第一次起就 active；0.5b 家目录拷回并 `chown -R ollama:ollama`（`cp -r ~/.ollama/models/. 目标/` 拷内容，第 48 次的 models/models 嵌套坑没重现）。
- 与第 22/23/25/28/30/44/50 次相同：这次 tar 包解出来的 `/usr/local/lib/ollama` 权限又是 770（第 19/20/21/27/31/32/45/46/47/48/49/51/53/54 次是 755），起服务前 `chmod 755` 修掉，之后 ollama 用户跑 llama-server --version（0.9.0-dev）一次通过。教训不变：每次装完先看权限、先以 ollama 用户跑一次 llama-server --version 再往下走，别赌。
- 磁盘时序（第二十次的教训）：开局根盘剩 6.9G，装完 Ollama 后剩 5.0G，7b（4.7G）+ nomic（0.27G）不够；这次在拉模型前先清了 cuda_v12/v13 + vulkan（约 2.4G，清之前核过 /dev/nvidia* 与 /proc/driver/nvidia 均不存在），清后剩 6.5G 再拉，7b 加载正常、/chat 正常，证明删库安全。拉取期间未重启 ollama 服务（第 15 次教训）。
- 模型：qwen2.5:0.5b a8b0c5157701（家目录拷回，380M）、qwen2.5:7b 845dbda0ea48（4.7GB，重拉，约 27.5 分钟，前段约 3.5–3.8 MB/s、中段约 2.5 MB/s、收尾约 1.7–2.5 MB/s）、nomic-embed-text 0a109f422b47（274MB，重拉，约 95 秒），digest 与 S2-4 一致；`ollama list` 三模型齐全。注意：7b 的 partial 文件是稀疏文件，看 du 才是真实进度；本次 watcher（sleep 120 秒 + du，grep `ollama list` 判 7b 在列，不用 pgrep -f、不直接 poll 拉取会话）的 du 读数（blobs 目录含 0.5b 的 380M：约 2 分钟 821M、约 4 分钟 1.2G、约 6 分钟 1.7G、约 8 分钟 2.1G、约 10 分钟 2.4G、约 12 分钟 2.7G、约 14 分钟 3.0G、约 16 分钟 3.3G、约 18 分钟 3.5G、约 20 分钟 3.8G、约 22 分钟 4.1G、约 24 分钟 4.4G、约 26 分钟 4.7G、约 28 分钟 4.8G 完成）显示拉取匀速约 2.5–3.8 MB/s；别因进度条数字就误判卡死、也别中途杀掉重拉。
- 聊天服务：7b 拉完后才起（默认模型已是 7b；7b 未到之前起服务 /chat 会报 503），setsid 形式（第 23 次的教训）。起服务那次 exec 报 output_drain_timeout，是已知情况（第 25 次的教训：server.py 子进程还在跑，不是起失败），/health 当即 ok=true，不用杀它。本次第一次 /chat 在 120 秒时报 model_unavailable（第 44 次的冷启动教训重现：模型刚拉完、首次加载 + 生成超过了 120 秒超时；`ollama ps` 已见 7b 在跑 5.1GB、100% CPU，说明模型正在加载、不是服务坏了），等加载完重试一次即正常回复（28.1 秒）。教训不变：第一次 /chat 若报 model_unavailable，先看 `ollama ps` 确认 7b 是否在加载，在加载就等一会儿重试，不要反复重启服务或重拉模型。
- 验证：/health ok=true、model_present=true（三模型在列）；/chat 实测“你好，请用一句话介绍你自己”→“你好，我叫Qwen，是来自阿里云的大规模语言模型，很高兴为你服务。”（model=ollama-local，tokens 35/21，耗时 28.1s，$0）；`ollama ps` 见 qwen2.5:7b 845dbda0ea48 在跑（5.1GB，100% CPU）。pytest 已升到 9.2.0。根盘剩 1.9G。

## 第五十六次换机重起补充（2026-11-26 约 16:33 CST 换机，约 17:55 CST 恢复完成）

- 本次换机时间按本机 boot（2026-11-26 08:33 UTC）计。第 55 次恢复刚在约 15:30 CST 完成（提交 f749526），约一小时后本机又被换掉，55 次的本地安装与模型全部清零；GitHub 上的提交未受影响。
- 本次无新坑，老步骤一次走通：zstd 1.5.5 已装、开机无 apt 锁进程，全程没走 apt（cogentco 仍在源里，没删——下次如需 apt 仍须按 README 重删，rm + tee 重建或 sed 行内替换，见第 27/52 次）；本地包 sha256 已验 1df9d622…，`zstd -dc` 流式解压到 /usr/local（第 53 次的坑没重现：解压写 `-C /usr/local`，解完先 `ls /usr/local/bin/ollama` 核对位置），Ollama 0.40.17；useradd 按官方形式一次建对（`useradd -r -s /bin/false -U -m -d /usr/share/ollama ollama`，带 `-m -d`，第 21/31 次的坑没重现）；systemd 服务 + 代理 drop-in（取自 /etc/environment），服务第一次起就 active；0.5b 家目录拷回并 `chown -R ollama:ollama`（`cp -r ~/.ollama/models/. 目标/` 拷内容，第 48 次的 models/models 嵌套坑没重现）。
- 与第 19/20/21/27/31/32/45/46/47/48/49/51/53/54 次相同：这次 tar 包解出来的 `/usr/local/lib/ollama` 权限直接就是 755（不是 770），ollama 用户跑 llama-server --version（0.9.0-dev）一次通过。教训不变：每次装完先看权限、先以 ollama 用户跑一次 llama-server --version 再往下走，别赌。
- 磁盘时序（第二十次的教训）：开局根盘剩 6.9G，装完 Ollama 后剩 5.0G，7b（4.7G）+ nomic（0.27G）不够；这次在拉模型前先清了 cuda_v12/v13 + vulkan（约 2.4G，清之前核过 /dev/nvidia* 与 /proc/driver/nvidia 均不存在），清后剩 6.8G 再拉，7b 加载正常、/chat 正常，证明删库安全。拉取期间未重启 ollama 服务（第 15 次教训）。
- 模型：qwen2.5:0.5b a8b0c5157701（家目录拷回，380M）、qwen2.5:7b 845dbda0ea48（4.7GB，重拉，约 27 分钟，前段约 3.5–3.8 MB/s、中段约 2.5 MB/s、收尾约 2.5 MB/s）、nomic-embed-text 0a109f422b47（274MB，重拉，约 99 秒），digest 与 S2-4 一致；`ollama list` 三模型齐全。注意：7b 的 partial 文件是稀疏文件，看 du 才是真实进度；本次 du 读数（blobs 目录含 0.5b 的 380M：约 2 分钟 827M、约 7 分钟 1.8G、约 9 分钟 2.2G、约 11 分钟 2.5G、约 13 分钟 2.8G、约 15 分钟 3.1G、约 17 分钟 3.4G、约 19 分钟 3.7G、约 21 分钟 4.0G、约 23 分钟 4.3G、约 25 分钟 4.5G、约 27 分钟 4.8G 完成）显示拉取匀速约 2.5 MB/s；别因进度条数字就误判卡死、也别中途杀掉重拉。
- 聊天服务：7b 拉完后才起（默认模型已是 7b；7b 未到之前起服务 /chat 会报 503），setsid 形式（第 23 次的教训）。起服务那次 exec 报 output_drain_timeout，是已知情况（第 25 次的教训：server.py 子进程还在跑，不是起失败），/health 当即 ok=true，不用杀它。本次第一次 /chat 一次通过（72.4 秒，未触发第 44 次的冷启动 120 秒超时），model_unavailable 的教训仍保留——若报该错，先看 `ollama ps` 确认 7b 是否在加载，在加载就等一会儿重试，不要反复重启服务或重拉模型。
- 验证：/health ok=true、model_present=true（三模型在列）；/chat 实测“你好，请用一句话介绍你自己”→“你好，我叫Qwen，是来自阿里云的大规模语言模型，很高兴为你服务。”（model=ollama-local，tokens 35/21，耗时 72.4s，$0）；`ollama ps` 见 qwen2.5:7b 845dbda0ea48 在跑（5.1GB，100% CPU）。pytest 已升到 9.2.0。根盘剩 1.9G。

## 第五十七次换机重起补充（2026-11-26 约 18:34 CST 换机，约 19:31 CST 恢复完成）

- 本次换机时间按本机 boot（2026-11-26 10:34 UTC）计。第 56 次恢复刚在约 17:55 CST 完成（提交 e53ca3e），不到一小时本机又被换掉，56 次的本地安装与模型全部清零；GitHub 上的提交未受影响。
- 本次无新坑，老步骤一次走通：zstd 1.5.5 已装、开机无 apt 锁进程，全程没走 apt（cogentco 仍在源里，没删——下次如需 apt 仍须按 README 重删，rm + tee 重建或 sed 行内替换，见第 27/52 次）；本地包 sha256 已验 1df9d622…，`zstd -dc` 流式解压到 /usr/local（第 53 次的坑没重现：解压写 `-C /usr/local`，解完先 `ls /usr/local/bin/ollama` 核对位置），Ollama 0.40.17；useradd 按官方形式一次建对（`useradd -r -s /bin/false -U -m -d /usr/share/ollama ollama`，带 `-m -d`，第 21/31 次的坑没重现）；systemd 服务 + 代理 drop-in（取自 /etc/environment），服务第一次起就 active；0.5b 家目录拷回并 `chown -R ollama:ollama`（`cp -a ~/.ollama/models/. 目标/` 拷内容，第 48 次的 models/models 嵌套坑没重现）。
- 与第 22/23/25/28/30/44/50/55 次相同：这次 tar 包解出来的 `/usr/local/lib/ollama` 权限又是 770（第 19/20/21/27/31/32/45/46/47/48/49/51/53/54/56 次是 755），起服务前 `chmod 755` 修掉，之后 ollama 用户跑 llama-server --version（0.9.0-dev）一次通过。教训不变：每次装完先看权限、先以 ollama 用户跑一次 llama-server --version 再往下走，别赌。
- 磁盘时序（第二十次的教训）：开局根盘剩 6.9G，装完 Ollama 后剩 5.0G，7b（4.7G）+ nomic（0.27G）不够；这次在拉模型前先清了 cuda_v12/v13 + vulkan（约 2.4G，清之前核过 /dev/nvidia* 与 /proc/driver/nvidia 均不存在），清后剩 6.5G 再拉，7b 加载正常、/chat 正常，证明删库安全。拉取期间未重启 ollama 服务（第 15 次教训）。
- 模型：qwen2.5:0.5b a8b0c5157701（家目录拷回，380M）、qwen2.5:7b 845dbda0ea48（4.7GB，重拉，约 27.7 分钟：起步约 48 MB/s 的突发、随后稳定约 2.5 MB/s）、nomic-embed-text 0a109f422b47（274MB，重拉，约 138 秒含写 manifest），digest 与 S2-4 一致；`ollama list` 三模型齐全。注意：7b 的 partial 文件是稀疏文件，看 du 才是真实进度；本次 watcher（sleep 300/600 秒 + du，`pgrep -x ollama` 判拉取进程存活，不用 pgrep -f、不直接 poll 拉取会话）的 du 读数（blobs 目录含 0.5b 的 380M：约 5 分钟 1.8G、约 15 分钟 3.2G、约 25 分钟 4.7G、约 27.7 分钟完成）显示拉取匀速约 2.5 MB/s；别因进度条数字就误判卡死、也别中途杀掉重拉。
- 聊天服务：7b 拉完后才起（默认模型已是 7b；7b 未到之前起服务 /chat 会报 503），setsid 形式（第 23 次的教训）。起服务那次 exec 报 output_drain_timeout，是已知情况（第 25 次的教训：server.py 子进程还在跑，不是起失败），/health 当即 ok=true，不用杀它。本次第一次 /chat 一次通过（87.5 秒，未触发第 44 次的冷启动 120 秒超时——第 55 次第一次曾超时、重试才通），model_unavailable 的教训仍保留——若报该错，先看 `ollama ps` 确认 7b 是否在加载，在加载就等一会儿重试，不要反复重启服务或重拉模型。
- 验证：/health ok=true、model_present=true（三模型在列）；/chat 实测“你好，请用一句话介绍你自己”→“你好，我叫Qwen，是来自阿里云的大规模语言模型，很高兴为你服务。”（model=ollama-local，tokens 35/21，耗时 87.5s，$0）；`ollama ps` 见 qwen2.5:7b 845dbda0ea48 在跑（5.1GB，100% CPU）。pytest 已升到 9.2.0。根盘剩 1.9G。

## 第五十八次换机重起补充（2026-11-26 约 20:42 CST 换机，约 22:09 CST 恢复完成）

- 本次换机时间按本机 boot（2026-11-26 12:42 UTC）计。第 57 次恢复刚在约 19:31 CST 完成（提交 8a66cb5），约一个半小时后本机又被换掉，57 次的本地安装与模型全部清零；GitHub 上的提交未受影响。
- 本次无新坑，老步骤一次走通：zstd 1.5.5 已装、开机无 apt 锁进程，全程没走 apt（cogentco 仍在源里，没删——下次如需 apt 仍须按 README 重删，rm + tee 重建或 sed 行内替换，见第 27/52 次）；本地包 sha256 已验 1df9d622…，`zstd -dc` 流式解压到 /usr/local（第 53 次的坑没重现：解压写 `-C /usr/local`，解完先 `ls /usr/local/bin/ollama` 核对位置），Ollama 0.40.17；useradd 按官方形式一次建对（`useradd -r -s /bin/false -U -m -d /usr/share/ollama ollama`，带 `-m -d`，另加 video/render 组，第 21/31 次的坑没重现）；systemd 服务按官方 unit 重建 + 代理 drop-in（取自 /etc/environment），服务第一次起就 active；0.5b 家目录拷回并 `chown -R ollama:ollama`（`cp -a ~/.ollama/models/. 目标/` 拷内容，第 48 次的 models/models 嵌套坑没重现）。
- 与第 19/20/21/27/31/32/45/46/47/48/49/51/53/54/56 次相同：这次 tar 包解出来的 `/usr/local/lib/ollama` 权限直接就是 755（不是 770），ollama 用户跑 llama-server --version（0.9.0-dev）一次通过。教训不变：每次装完先看权限、先以 ollama 用户跑一次 llama-server --version 再往下走，别赌。
- 磁盘时序（第二十次的教训）：开局根盘剩 6.9G，装完 Ollama 后剩 5.0G，7b（4.7G）+ nomic（0.27G）不够；这次在拉模型前先清了 cuda_v12/v13 + vulkan（约 2.4G，清之前核过 /dev/nvidia* 与 /proc/driver/nvidia 均不存在），清后剩 6.6G 再拉，7b 加载正常、/chat 正常，证明删库安全。拉取期间未重启 ollama 服务（第 15 次教训）。
- 模型：qwen2.5:0.5b a8b0c5157701（家目录拷回，380M）、qwen2.5:7b 845dbda0ea48（4.7GB，重拉，约 30 分钟，起步约 3.5 MB/s、随后约 2.5 MB/s 匀速）、nomic-embed-text 0a109f422b47（274MB，重拉，约 96 秒），digest 与 S2-4 一致；`ollama list` 三模型齐全。注意：7b 的 partial 文件是稀疏文件，看 du 才是真实进度；本次 watcher（sleep 300 秒 + du，`ollama list` 判 7b 在列，不用 pgrep -f、不直接 poll 拉取会话）的 du 读数（blobs 目录含 0.5b 的 380M：约 6 分钟 1.6G、约 11 分钟 2.5G、约 16 分钟 3.2G、约 21 分钟 3.9G、约 26 分钟 4.7G、约 31 分钟 4.8G 完成）显示拉取匀速约 2.5 MB/s；别因进度条数字就误判卡死、也别中途杀掉重拉。
- 聊天服务：7b 拉完后才起（默认模型已是 7b；7b 未到之前起服务 /chat 会报 503），setsid 形式（第 23 次的教训）。起服务那次 exec 报 output_drain_timeout，是已知情况（第 25 次的教训：server.py 子进程还在跑，不是起失败），/health 当即 ok=true，不用杀它。本次第一次 /chat 一次通过（109.1 秒，接近 120 秒上限但未触发第 44 次的冷启动超时；是历次最慢的一次，纯 CPU 7b 正常波动），model_unavailable 的教训仍保留——若报该错，先看 `ollama ps` 确认 7b 是否在加载，在加载就等一会儿重试，不要反复重启服务或重拉模型。
- 验证：/health ok=true、model_present=true（三模型在列）；/chat 实测“你好，请用一句话介绍你自己”→“你好，我叫Qwen，是来自阿里云的大规模语言模型，很高兴为你服务。”（model=ollama-local，tokens 35/21，耗时 109.1s，$0）；`ollama ps` 见 qwen2.5:7b 845dbda0ea48 在跑（5.1GB，100% CPU）。pytest 已升到 9.2.0。根盘剩 1.9G。

## 第五十九次换机重起补充（2026-11-26 约 22:31 CST 换机，约 23:21 CST 恢复完成）

- 本次换机时间按本机 boot（2026-11-26 14:31 UTC）计。第 58 次恢复刚在约 22:09 CST 完成（提交 0eb3a93），约半小时后本机又被换掉，58 次的本地安装与模型全部清零；GitHub 上的提交未受影响。
- 本次无新坑，老步骤一次走通：zstd 这次又没了，开机无 apt 锁进程；按第 14/23/25 次的办法，`dpkg-deb -x` 从本地缓存取回 zstd 1.5.5，全程没走 apt；cogentco 仍在源里，没删——下次如需 apt 仍须按 README 重删（rm + tee 重建或 sed 行内替换，见第 27/52 次）；本地包 sha256 已验 1df9d622…，`zstd -dc` 流式解压到 /usr/local（第 53 次的坑没重现：解压写 `-C /usr/local`，解完先 `ls /usr/local/bin/ollama` 核对位置），Ollama 0.40.17；useradd 按官方形式一次建对（`useradd -r -s /bin/false -U -m -d /usr/share/ollama ollama`，带 `-m -d`，另加 video/render 组，第 21/31 次的坑没重现）；systemd 服务按官方 unit 重建 + 代理 drop-in（取自 /etc/environment），服务第一次起就 active；0.5b 家目录拷回并 `chown -R ollama:ollama`（`cp -a ~/.ollama/models/. 目标/` 拷内容，第 48 次的 models/models 嵌套坑没重现）。
- 与第 22/23/25/28/30/44/50/55/57 次相同：这次 tar 包解出来的 `/usr/local/lib/ollama` 权限又是 770（第 19/20/21/27/31/32/45/46/47/48/49/51/53/54/56/58 次是 755），起服务前 `chmod 755` 修掉，之后 ollama 用户跑 llama-server --version（0.9.0-dev）一次通过。教训不变：每次装完先看权限、先以 ollama 用户跑一次 llama-server --version 再往下走，别赌。
- 磁盘时序（第二十次的教训）：开局根盘剩 7.1G，装完 Ollama 后剩 5.1G，7b（4.7G）+ nomic（0.27G）不够；这次在拉模型前先清了 cuda_v12/v13 + vulkan（约 2.4G，清之前核过 /dev/nvidia* 与 /proc/driver/nvidia 均不存在），清后剩 6.6G 再拉，7b 加载正常、/chat 正常，证明删库安全。拉取期间未重启 ollama 服务（第 15 次教训）。
- 模型：qwen2.5:0.5b a8b0c5157701（家目录拷回，380M）、qwen2.5:7b 845dbda0ea48（4.7GB，重拉，约 28 分钟，起步约 3.5 MB/s、随后约 2.5 MB/s 匀速）、nomic-embed-text 0a109f422b47（274MB，重拉，约 93 秒），digest 与 S2-4 一致；`ollama list` 三模型齐全。注意：7b 的 partial 文件是稀疏文件，看 du 才是真实进度；本次 du 读数（blobs 目录含 0.5b 的 380M：约 10 分钟 2.4G、约 20 分钟 3.9G、约 30 分钟 4.8G 完成）显示拉取匀速约 2.5 MB/s；别因进度条数字就误判卡死、也别中途杀掉重拉。
- 聊天服务：7b 拉完后才起（默认模型已是 7b；7b 未到之前起服务 /chat 会报 503），setsid 形式（第 23 次的教训）。起服务那次 exec 报 output_drain_timeout，是已知情况（第 25 次的教训：server.py 子进程还在跑，不是起失败），/health 当即 ok=true，不用杀它。本次第一次 /chat 一次通过（72.7 秒，未触发第 44 次的冷启动 120 秒超时），model_unavailable 的教训仍保留——若报该错，先看 `ollama ps` 确认 7b 是否在加载，在加载就等一会儿重试，不要反复重启服务或重拉模型。
- 验证：/health ok=true、model_present=true（三模型在列）；/chat 实测“你好，请用一句话介绍你自己”→“你好，我叫Qwen，是来自阿里云的大规模语言模型，很高兴为你服务。”（model=ollama-local，tokens 35/21，耗时 72.7s，$0）；`ollama ps` 见 qwen2.5:7b 845dbda0ea48 在跑（5.1GB，100% CPU）。根盘剩 2.0G。

## 第六十次换机重起补充（2026-11-27 约 00:31 CST 换机，约 01:44 CST 恢复完成）

- 本次换机时间按本机 boot（2026-11-26 16:31 UTC）计。第 59 次恢复刚在约 23:21 CST 完成（提交 7d564d4），约 1 小时 10 分钟后本机又被换掉，59 次的本地安装与模型全部清零；GitHub 上的提交未受影响。
- 本次无新坑，老步骤一次走通：zstd 这次已装（/usr/bin/zstd），全程没走 apt、没用 dpkg-deb；cogentco 仍在源里，没删——下次如需 apt 仍须按 README 重删（rm + tee 重建或 sed 行内替换，见第 27/52 次）；本地包 sha256 已验 1df9d622…，`zstd -dc` 流式解压到 /usr/local，Ollama 0.40.17；useradd 按官方形式一次建对（`useradd -r -s /bin/false -U -m -d /usr/share/ollama ollama`，带 `-m -d`，另加 video/render 组，第 21/31 次的坑没重现）；systemd 服务按官方 unit 重建 + 代理 drop-in（取自 /etc/environment），服务第一次起就 active；0.5b 家目录拷回并 `chown -R ollama:ollama`（`cp -a ~/.ollama/models/. 目标/` 拷内容，第 48 次的 models/models 嵌套坑没重现）。
- 与第 19/20/21/27/31/32/45/46/47/48/49/51/53/54/56/58 次相同：这次 tar 包解出来的 `/usr/local/lib/ollama` 权限直接就是 755（第 22/23/25/28/30/44/50/55/57/59 次是 770），llama-server 以 ollama 用户一次跑通（version 0.9.0-dev）；但 770 的教训仍保留——装完先看权限、先以 ollama 用户跑一次 llama-server --version 再往下走，别赌。
- 磁盘时序（第二十次的教训）：开局根盘剩 6.9G，装完 Ollama 后剩 5.1G，7b（4.7G）+ nomic（0.27G）不够；这次在拉模型前先清了 cuda_v12/v13 + vulkan（约 2.4G，清之前核过 /dev/nvidia* 与 /proc/driver/nvidia 均不存在），清后剩 6.9G 再拉，7b 加载正常、/chat 正常，证明删库安全。拉取期间未重启 ollama 服务（第 15 次教训）。
- 模型：qwen2.5:0.5b a8b0c5157701（家目录拷回，380M）、qwen2.5:7b 845dbda0ea48（4.7GB，重拉）、nomic-embed-text 0a109f422b47（274MB，重拉），digest 与 S2-4 一致；`ollama list` 三模型齐全。两 pull 合计约 31 分钟（7b 起步约 3.7–7.4 MB/s、随后约 3.4–4.5 MB/s）；7b 的 partial 文件是稀疏文件，看 du 才是真实进度，别因进度条数字就误判卡死、也别中途杀掉重拉。
- 聊天服务：7b 拉完后才起（默认模型已是 7b；7b 未到之前起服务 /chat 会报 503），setsid 形式（第 23 次的教训）。起服务那次 exec 报 output_drain_timeout，是已知情况（第 25 次的教训：server.py 子进程还在跑，不是起失败），/health 当即 ok=true，不用杀它。本次第一次 /chat 一次通过（62.7 秒，未触发第 44 次的冷启动 120 秒超时），model_unavailable 的教训仍保留——若报该错，先看 `ollama ps` 确认 7b 是否在加载，在加载就等一会儿重试，不要反复重启服务或重拉模型。
- 验证：/health ok=true、model_present=true（三模型在列）；/chat 实测“你好，请用一句话介绍你自己”→“你好，我叫Qwen，是来自阿里云的大规模语言模型，很高兴为你服务。”（model=ollama-local，tokens 35/21，耗时 62.7s，$0）；`ollama ps` 见 qwen2.5:7b 845dbda0ea48 在跑（5.1GB，100% CPU）。根盘剩 1.9G。

## 第六十一次换机重起补充（2026-11-27 约 02:37 CST 换机，约 03:13 CST 恢复完成）

- 本次换机时间按本机 boot（2026-11-26 18:37 UTC）计。第 60 次恢复刚在约 01:44 CST 完成（提交 02a4b1a），不到 1 小时后本机又被换掉，60 次的本地安装与模型全部清零；GitHub 上的提交未受影响。
- 本次无新坑，老步骤一次走通：zstd 这次又没了，开机有 os-intent 重放进程（apt-get update，pid 1038）在占 apt/dpkg 锁，不要杀它；按第 14/23/25 次的办法，`dpkg-deb -x` 从本地缓存取回 zstd 1.5.5，全程没走 apt；cogentco 仍在源里，没删——下次如需 apt 仍须按 README 重删（rm + tee 重建或 sed 行内替换，见第 27/52 次）；本地包 sha256 已验 1df9d622…，`zstd -dc` 流式解压到 /usr/local（第 53 次的坑没重现：解压写 `-C /usr/local`，解完先 `ls /usr/local/bin/ollama` 核对位置），Ollama 0.40.17；useradd 按官方形式一次建对（`useradd -r -s /bin/false -U -m -d /usr/share/ollama ollama`，带 `-m -d`，另加 video/render 组，第 21/31 次的坑没重现）；systemd 服务按官方 unit 重建 + 代理 drop-in（取自 /etc/environment），服务第一次起就 active；0.5b 家目录拷回并 `chown -R ollama:ollama`（`cp -r ~/.ollama/models/* 目标/` 拷内容，第 48 次的 models/models 嵌套坑没重现）。
- 与第 19/20/21/27/31/32/45/46/47/48/49/51/53/54/56/58/60 次相同：这次 tar 包解出来的 `/usr/local/lib/ollama` 权限直接就是 755（第 22/23/25/28/30/44/50/55/57/59 次是 770），llama-server 以 ollama 用户一次跑通（version 0.9.0-dev）；但 770 的教训仍保留——装完先看权限、先以 ollama 用户跑一次 llama-server --version 再往下走，别赌。
- 磁盘时序（第二十次的教训）：开局根盘剩 7.4G，装完 Ollama 后剩 5.6G，7b（4.7G）+ nomic（0.27G）不够；这次在拉模型前先清了 cuda_v12/v13 + vulkan（约 2.4G，清之前核过 /dev/nvidia* 与 /proc/driver/nvidia 均不存在），清后剩 7.2G 再拉，7b 加载正常、/chat 正常，证明删库安全。拉取期间未重启 ollama 服务（第 15 次教训）。
- 模型：qwen2.5:0.5b a8b0c5157701（家目录拷回，397MB）、qwen2.5:7b 845dbda0ea48（4.7GB，重拉，18:42:34–19:09:30 UTC，约 27 分钟，约 2.6–3 MB/s）、nomic-embed-text 0a109f422b47（274MB，重拉，约 91 秒），digest 与 S2-4 一致；`ollama list` 三模型齐全。注意：7b 的 partial 文件是稀疏文件，看 du 才是真实进度；本次 du 读数（partial 文件：约 2.5 分钟 396M、约 7 分钟 1.2G、约 13 分钟 2.4G、约 27 分钟完成）显示拉取匀速约 2.6–3 MB/s；别因进度条数字就误判卡死、也别中途杀掉重拉。
- 聊天服务：7b 拉完后才起（默认模型已是 7b；7b 未到之前起服务 /chat 会报 503），setsid 形式（第 23 次的教训）。起服务那次 exec 报 output_drain_timeout，是已知情况（第 25 次的教训：server.py 子进程还在跑，不是起失败），/health 当即 ok=true，不用杀它。本次第一次 /chat 一次通过（68.0 秒，未触发第 44 次的冷启动 120 秒超时），model_unavailable 的教训仍保留——若报该错，先看 `ollama ps` 确认 7b 是否在加载，在加载就等一会儿重试，不要反复重启服务或重拉模型。
- 验证：/health ok=true、model_present=true（三模型在列）；/chat 实测“你好，请用一句话介绍你自己”→“你好，我叫Qwen，是来自阿里云的大规模语言模型，很高兴为你服务。”（model=ollama-local，tokens 35/21，耗时 68.0s，$0）；`ollama ps` 见 qwen2.5:7b 845dbda0ea48 在跑（5.1GB，100% CPU）。根盘剩 1.9G。

## 第六十二次换机重起补充（2026-11-27 约 04:45 CST 换机，约 05:46 CST 恢复完成）

- 本次换机时间按本机 boot（2026-11-26 20:45 UTC）计。第 61 次恢复刚在约 03:13 CST 完成（提交 ab6ea8b），约 1 小时 52 分钟后本机又被换掉，61 次的本地安装与模型全部清零；GitHub 上的提交未受影响。
- 本次恢复分两段：上一轮恢复子代理 32f5f419（约 05:06 CST 派发）已被取消、未完成，但它已装回 Ollama 并在跑（`ollama serve` PID 8129，约 05:07 UTC 起，systemd 服务 active + 代理 drop-in 已建）、0.5b 已在列、7b 已拉到 1.8G（partial 文件 sha256-2bada8a74506…）。本轮未假设它做完，每一步自己核实：Ollama 0.40.17、服务 active、7b partial 真实存在（du 1.8G），确认无误后只续拉、不重装。
- 本次新情况（磁盘与 GPU 库）：本机 `/usr/local/lib/ollama` 只有 35M，里面根本没有 cuda_v12/v13/vulkan（上一轮的安装或镜像里就不带），所以“拉模型前先清 GPU 库约 2.4G”这一步本次无库可清、直接跳过；开局根盘剩 4.7G，7b 剩余约 2.9G + nomic 0.27G，余量够用，未触发 ENOSPC。/dev/nvidia* 与 /proc/driver/nvidia 均不存在（本机无 GPU）。zstd 本次全程没用到（无重装）、cogentco 没删（没走 apt）——下次如需 apt 仍须按 README 重删（rm + tee 重建或 sed 行内替换，见第 27/52 次）。
- 与第 19/20/21/27/31/32/45/46/47/48/49/51/53/54/56/58/60/61 次相同：这次 `/usr/local/lib/ollama` 权限直接就是 755（第 22/23/25/28/30/44/50/55/57/59 次是 770），llama-server 以 ollama 用户一次跑通（version 0.9.0-dev）；但 770 的教训仍保留——装完先看权限、先以 ollama 用户跑一次 llama-server --version 再往下走，别赌。
- 模型：qwen2.5:0.5b a8b0c5157701（397MB，上一轮已在列，无需拷回）、qwen2.5:7b 845dbda0ea48（4.7GB，上一轮 partial 1.8G 续拉，05:25–05:43 CST 约 18 分钟，约 2.7 MB/s，服务未重启、续传一次成功，第 15 次的“重启打断续传损坏”坑没重现）、nomic-embed-text 0a109f422b47（274MB，重拉，约 2 分钟），digest 与 S2-4 一致；`ollama list` 三模型齐全。注意：7b 的 partial 文件是稀疏文件，看 du 才是真实进度；本次 du 读数（续拉起点 1.8G、约 5 分钟 2.6G、约 9 分钟 3.3G、约 14 分钟 3.9G、约 18 分钟完成）显示拉取匀速约 2.7 MB/s；别因进度条数字就误判卡死、也别中途杀掉重拉。
- 聊天服务：7b 拉完后才起（默认模型已是 7b；7b 未到之前起服务 /chat 会报 503），setsid 形式（第 23 次的教训）。起服务那次 exec 报 output_drain_timeout，是已知情况（第 25 次的教训：server.py 子进程还在跑，不是起失败），/health 当即 ok=true，不用杀它。本次第一次 /chat 一次通过（81.0 秒，未触发第 44 次的冷启动 120 秒超时），model_unavailable 的教训仍保留——若报该错，先看 `ollama ps` 确认 7b 是否在加载，在加载就等一会儿重试，不要反复重启服务或重拉模型。
- 验证：/health ok=true、model_present=true（三模型在列）；/chat 实测“你好，请用一句话介绍你自己”→“你好，我叫Qwen，是来自阿里云的大规模语言模型。”（model=ollama-local，tokens 35/17，耗时 81.0s，$0）；`ollama ps` 见 qwen2.5:7b 845dbda0ea48 在跑（5.1GB，100% CPU）。根盘剩 1.9G。

## 第六十三次换机重起补充（2026-11-27 约 06:34 CST 换机，约 07:13 CST 恢复完成）

- 本次换机时间按本机 boot（2026-11-26 22:34 UTC）计。第 62 次恢复刚在约 05:47 CST 完成（提交 9ee7adb），约 47 分钟后本机又被换掉，62 次的本地安装与模型全部清零；GitHub 上的提交未受影响。
- 本次无新坑，老步骤一次走通：zstd 这次已装（第 60 次后又一次在），全程没走 apt、没用 dpkg-deb；cogentco 仍在源里，没删——下次如需 apt 仍须按 README 重删（rm + tee 重建或 sed 行内替换，见第 27/52 次）；本地包 sha256 已验 1df9d622…，`zstd -dc` 流式解压到 /usr/local（第 53 次的坑没重现：解压写 `-C /usr/local`，解完先 `ls /usr/local/bin/ollama` 核对位置），Ollama 0.40.17；useradd 按官方形式一次建对（`useradd -r -s /bin/false -U -m -d /usr/share/ollama ollama`，带 `-m -d`，另加 video/render 组，第 21/31 次的坑没重现）；systemd 服务按官方 unit 重建 + 代理 drop-in（取自 /etc/environment），服务第一次起就 active；0.5b 家目录拷回并 `chown -R ollama:ollama`（`cp -a ~/.ollama/models/. 目标/` 拷内容，第 48 次的 models/models 嵌套坑没重现）。
- 与第 19/20/21/27/31/32/45/46/47/48/49/51/53/54/56/58/60/61/62 次相同：这次 tar 包解出来的 `/usr/local/lib/ollama` 权限直接就是 755（第 22/23/25/28/30/44/50/55/57/59 次是 770），llama-server 以 ollama 用户一次跑通（version 0.9.0-dev）；但 770 的教训仍保留——装完先看权限、先以 ollama 用户跑一次 llama-server --version 再往下走，别赌。
- 磁盘时序（第二十次的教训）：开局根盘剩 6.9G，装完 Ollama 后剩约 5.0G，7b（4.7G）+ nomic（0.27G）不够；这次在拉模型前先清了 cuda_v12/v13 + vulkan（约 2.4G，清之前核过 /dev/nvidia* 与 /proc/driver/nvidia 均不存在），清后剩 6.6–6.7G 再拉，7b 加载正常、/chat 正常，证明删库安全。拉取期间未重启 ollama 服务（第 15 次教训）。注意：本次 ~/.ollama/models 只有 0.5b（380M），7b 没有 partial 可续传，只能从头重拉。
- 模型：qwen2.5:0.5b a8b0c5157701（家目录拷回，397MB）、qwen2.5:7b 845dbda0ea48（4.7GB，从头重拉，22:42:33–23:09:xx UTC，约 27 分钟，约 2.5–3.7 MB/s）、nomic-embed-text 0a109f422b47（274MB，重拉，约 91 秒），digest 与 S2-4 一致；`ollama list` 三模型齐全。注意：7b 的 partial 文件是稀疏文件，看 du 才是真实进度；本次 watcher（sleep 600/780 秒 + du + `ollama list`，`pgrep -x ollama` 判服务存活，不用 pgrep -f、不直接 poll 拉取会话）的 du 读数（blobs 目录含 0.5b 的 380M：约 10.5 分钟 2.3G、约 24 分钟 4.5G、约 27 分钟完成）显示拉取匀速约 2.5–3.7 MB/s；别因进度条数字就误判卡死、也别中途杀掉重拉。
- 聊天服务：7b 拉完后才起（默认模型已是 7b；7b 未到之前起服务 /chat 会报 503），setsid 形式（第 23 次的教训）。起服务那次 exec 报 output_drain_timeout，是已知情况（第 25 次的教训：server.py 子进程还在跑，不是起失败），/health 当即 ok=true，不用杀它。本次第一次 /chat 一次通过（66.8 秒，未触发第 44 次的冷启动 120 秒超时），model_unavailable 的教训仍保留——若报该错，先看 `ollama ps` 确认 7b 是否在加载，在加载就等一会儿重试，不要反复重启服务或重拉模型。
- 验证：/health ok=true、model_present=true（三模型在列）；/chat 实测“你好，请用一句话介绍自己。”→“你好，我叫Qwen，是来自阿里云的大规模语言模型。”（model=ollama-local，tokens 36/17，耗时 66.8s，$0）；`ollama ps` 见 qwen2.5:7b 845dbda0ea48 在跑（5.1GB，100% CPU）。根盘剩 1.9G。

## 第六十四次换机重起补充（2026-11-27 约 08:44 CST 换机，约 09:58 CST 恢复完成）

- 本次换机时间按本机 boot（2026-11-27 00:44 UTC）计。第 63 次恢复刚在约 07:13 CST 完成（提交 79b862e），约 1.5 小时后本机又被换掉，63 次的本地安装与模型全部清零；GitHub 上的提交未受影响。
- 本次无新坑，老步骤一次走通：zstd 1.5.5 已装（/usr/bin/zstd），全程没走 apt、没用 dpkg-deb，cogentco 未核——下次如需 apt 仍须按 README 重删（rm + tee 重建或 sed 行内替换，见第 27/52 次）；本地包 sha256 已验 1df9d622…，`zstd -dc` 流式解压到 /usr/local，Ollama 0.40.17；useradd 按官方形式一次建对（`useradd -r -s /bin/false -U -m -d /usr/share/ollama ollama`，带 `-m -d`，另加 video/render 组，第 21/31 次的坑没重现）；systemd 服务按官方 unit 重建 + 代理 drop-in（取自 /etc/environment），服务第一次起就 active；0.5b 家目录拷回并 `chown -R ollama:ollama`（`cp -r ~/.ollama/models/. 目标/` 拷内容，第 48 次的 models/models 嵌套坑没重现）。
- 与第 19/20/21/27/31/32/45/46/47/48/49/51/53/54/56/58/60/61/62/63 次相同：这次 tar 包解出来的 `/usr/local/lib/ollama` 权限直接就是 755（第 22/23/25/28/30/44/50/55/57/59 次是 770），llama-server 以 ollama 用户一次跑通（version 0.9.0-dev）；但 770 的教训仍保留——装完先看权限、先以 ollama 用户跑一次 llama-server --version 再往下走，别赌。
- 磁盘时序（第二十次的教训）：开局根盘剩 6.9G，装完 Ollama 后剩 5.1G，7b（4.7G）+ nomic（0.27G）不够；这次在拉模型前先清了 cuda_v12/v13 + vulkan（约 2.4G，清之前核过 /dev/nvidia* 与 /proc/driver/nvidia 均不存在），清后剩 6.8G 再拉，7b 加载正常、/chat 正常，证明删库安全。拉取期间未重启 ollama 服务（第 15 次教训）。注意：本次 ~/.ollama/models 只有 0.5b（380M），7b 没有 partial 可续传，只能从头重拉。
- 模型：qwen2.5:0.5b a8b0c5157701（家目录拷回，397MB）、qwen2.5:7b 845dbda0ea48（4.7GB，从头重拉，约 28 分钟；开局约 15 MB/s 冲到 5 MB/s 档，中段约 5 MB/s、后段约 2.6 MB/s、收尾约 1.7 MB/s）、nomic-embed-text 0a109f422b47（274MB，重拉，约 2 分钟），digest 与 S2-4 一致；`ollama list` 三模型齐全。注意：7b 的 partial 文件是稀疏文件，看 du 才是真实进度；本次 watcher（sleep 600/900/300 秒 + du + `ollama list`，不用 pgrep -f、不直接 poll 拉取会话）的 du 读数（partial 实占：约 10 分钟 2.1G、约 24 分钟 4.3G、约 28 分钟完成）显示拉取后段明显放慢；别因进度条数字就误判卡死、也别中途杀掉重拉。
- 聊天服务：7b 拉完后才起（默认模型已是 7b；7b 未到之前起服务 /chat 会报 503），setsid 形式（第 23 次的教训）。起服务那次 exec 报 output_drain_timeout，是已知情况（第 25 次的教训：server.py 子进程还在跑，不是起失败），/health 当即 ok=true，不用杀它。本次第一次 /chat 一次通过（62.5 秒，未触发第 44 次的冷启动 120 秒超时），model_unavailable 的教训仍保留——若报该错，先看 `ollama ps` 确认 7b 是否在加载，在加载就等一会儿重试，不要反复重启服务或重拉模型。
- 验证：/health ok=true、router_mode=live、model_present=true（三模型在列）；/chat 实测“你好，请用一句话介绍你自己”→“你好，我叫Qwen，是来自阿里云的大规模语言模型，很高兴为你服务。”（model=ollama-local，tokens 35/21，耗时 62.5s，$0）；`ollama ps` 见 qwen2.5:7b 845dbda0ea48 在跑（5.1GB，100% CPU）。根盘剩 1.9G。

## 第六十五次换机重起补充（2026-11-27 约 10:38 CST 换机，约 11:13 CST 恢复完成）

- 本次换机时间按本机 boot（2026-11-27 02:38 UTC）计。第 64 次恢复刚在约 09:58 CST 完成（提交 3f7b8e2），约 40 分钟后本机又被换掉，64 次的本地安装与模型全部清零；GitHub 上的提交未受影响。
- 本次无新坑，老步骤一次走通：zstd 这次又没了（/usr/bin/zstd 不在），开机有 os-intent 重放进程在跑 apt-get update（占 apt/dpkg 锁，不要杀它）；按第 14/23/25 次的办法，`dpkg-deb -x` 从本地缓存取回 zstd 1.5.5，全程没走 apt；cogentco 未核——下次如需 apt 仍须按 README 重删（rm + tee 重建或 sed 行内替换，见第 27/52 次）；本地包 sha256 已验 1df9d622…，`zstd -dc` 流式解压到 /usr/local，Ollama 0.40.17；useradd 按官方形式一次建对（`useradd -r -s /bin/false -U -m -d /usr/share/ollama ollama`，带 `-m -d`，另加 video/render 组，第 21/31 次的坑没重现）；systemd 服务按官方 unit 重建 + 代理 drop-in（取自 /etc/environment），服务第一次起就 active；0.5b 家目录拷回并 `chown -R ollama:ollama`（`cp -r ~/.ollama/models/. 目标/` 拷内容，第 48 次的 models/models 嵌套坑没重现）。
- 与第 22/23/25/28/30/44/50/55/57/59 次相同：这次 tar 包解出来的 `/usr/local/lib/ollama` 权限又是 770（第 19/20/21/27/31/32/45/46/47/48/49/51/53/54/56/58/60/61/62/63/64 次是 755），起服务前 `chmod 755` 修掉，之后 ollama 用户跑 llama-server --version（0.9.0-dev）一次通过。教训不变：每次装完先看权限、先以 ollama 用户跑一次 llama-server --version 再往下走，别赌。
- 磁盘时序（第二十次的教训）：开局根盘剩 7.4G，装完 Ollama 后剩 5.5G，7b（4.7G）+ nomic（0.27G）不够；这次在拉模型前先清了 cuda_v12/v13 + vulkan（约 2.4G，清之前核过 /dev/nvidia* 与 /proc/driver/nvidia 均不存在），清后剩 6.7G 再拉，7b 加载正常、/chat 正常，证明删库安全。拉取期间未重启 ollama 服务（第 15 次教训）。注意：本次 ~/.ollama/models 只有 0.5b（380M），7b 没有 partial 可续传，只能从头重拉。
- 模型：qwen2.5:0.5b a8b0c5157701（家目录拷回，397MB）、qwen2.5:7b 845dbda0ea48（4.7GB，从头重拉，约 28 分钟；开局约 19–59 MB/s，随后回落到 2.6–2.9 MB/s 档并维持到收尾，收尾约 1.9 MB/s）、nomic-embed-text 0a109f422b47（274MB，重拉，约 2 分钟），digest 与 S2-4 一致；`ollama list` 三模型齐全。注意：7b 的 partial 文件是稀疏文件，看 du 才是真实进度；本次 watcher（sleep 540/900/360 秒 + du + `ollama list`，不用 pgrep -f、不直接 poll 拉取会话）的 du 读数（partial 实占：约 9 分钟 1.9G、约 24 分钟 4.1G、约 28 分钟完成）显示拉取中段起稳定在 2.6–2.9 MB/s；别因进度条数字就误判卡死、也别中途杀掉重拉。
- 聊天服务：7b 拉完后才起（默认模型已是 7b；7b 未到之前起服务 /chat 会报 503），setsid 形式（第 23 次的教训）。起服务那次 exec 报 output_drain_timeout，是已知情况（第 25 次的教训：server.py 子进程还在跑，不是起失败），/health 当即 ok=true，不用杀它。本次第一次 /chat 一次通过（68.1 秒，未触发第 44 次的冷启动 120 秒超时），model_unavailable 的教训仍保留——若报该错，先看 `ollama ps` 确认 7b 是否在加载，在加载就等一会儿重试，不要反复重启服务或重拉模型。
- 验证：/health ok=true、router_mode=live、model_present=true（三模型在列）；/chat 实测“你好，请用一句话介绍你自己”→“你好，我叫Qwen，是来自阿里云的大规模语言模型。”（model=ollama-local，tokens 35/17，耗时 68.1s，$0）；`ollama ps` 见 qwen2.5:7b 845dbda0ea48 在跑（5.1GB，100% CPU）。根盘剩 1.9G。

## 第六十六次换机重起补充（2026-11-27 约 12:48 CST 换机，约 14:16 CST 恢复完成）

- 本次换机时间按本机 boot（2026-11-27 04:48 UTC）计。第 65 次恢复刚在约 11:13 CST 完成（提交 2596e63），约 1.5 小时后本机又被换掉，65 次的本地安装与模型全部清零；GitHub 上的提交未受影响。
- 本次无新坑，老步骤一次走通：zstd 1.5.5 已装、开机无 apt 锁进程，全程没走 apt（cogentco 仍在源里，没删——下次如需 apt 仍须按 README 重删，rm + tee 重建或 sed 行内替换，见第 27/52 次）；本地包 sha256 已验 1df9d622…，`zstd -dc` 流式解压到 /usr/local（第 53 次的坑没重现：解压写 `-C /usr/local`，解完先 `ls /usr/local/bin/ollama` 核对位置），Ollama 0.40.17；useradd 按官方形式一次建对（`useradd -r -s /bin/false -U -m -d /usr/share/ollama ollama`，带 `-m -d`，另加 video/render 组，第 21/31 次的坑没重现）；systemd 服务按官方 unit 重建 + 代理 drop-in（取自 /etc/environment），服务第一次起就 active；0.5b 家目录拷回并 `chown -R ollama:ollama`（`cp -a ~/.ollama/models/. 目标/` 拷内容，第 48 次的 models/models 嵌套坑没重现）。
- 与第 19/20/21/27/31/32/45/46/47/48/49/51/53/54/56/58/60/61 次相同：这次 tar 包解出来的 `/usr/local/lib/ollama` 权限直接就是 755（第 22/23/25/28/30/44/50/55/57/59/65 次是 770），llama-server 以 ollama 用户一次跑通（version 0.9.0-dev）；但 770 的教训仍保留——装完先看权限、先以 ollama 用户跑一次 llama-server --version 再往下走，别赌。
- 磁盘时序（第二十次的教训）：开局根盘剩 6.9G，装完 Ollama 后剩 5.0G，7b（4.7G）+ nomic（0.27G）不够；这次在拉模型前先清了 cuda_v12/v13 + vulkan（约 2.4G，清之前核过 /dev/nvidia* 与 /proc/driver/nvidia 均不存在），清后剩 6.9G 再拉，7b 加载正常、/chat 正常，证明删库安全。拉取期间未重启 ollama 服务（第 15 次教训）。
- 模型：qwen2.5:0.5b a8b0c5157701（家目录拷回，397MB）、qwen2.5:7b 845dbda0ea48（4.7GB，重拉，05:43:54–06:11:11 UTC，约 27.3 分钟，约 2.5–3.8 MB/s，收尾变慢）、nomic-embed-text 0a109f422b47（274MB，重拉，约 116 秒），digest 与 S2-4 一致；`ollama list` 三模型齐全。注意：7b 的 partial 文件是稀疏文件，看 du 才是真实进度；本次 du 读数（blobs 目录含 0.5b 的 380M：约 3 分钟 1008M、约 5 分钟 1.5G、约 7 分钟 2.0G、约 9.5 分钟 2.3G、约 11.5 分钟 2.6G、约 14 分钟 2.9G、约 16 分钟 3.3G、约 18 分钟 3.6G、约 20 分钟 3.9G、约 22.5 分钟 4.2G、约 24.5 分钟 4.5G/93%、约 27.3 分钟 4.8G 完成）显示拉取匀速约 2.5–3.8 MB/s；别因进度条数字就误判卡死、也别中途杀掉重拉。
- 聊天服务：7b 拉完后才起（默认模型已是 7b；7b 未到之前起服务 /chat 会报 503），setsid 形式（第 23 次的教训）。起服务那次 exec 报 output_drain_timeout，是已知情况（第 25 次的教训：server.py 子进程还在跑，不是起失败），/health 当即 ok=true，不用杀它。本次第一次 /chat 在 120 秒时报 model_unavailable（第 44/55 次的冷启动教训重现：模型刚拉完、首次加载 + 生成超过了 120 秒超时；`ollama ps` 已见 7b 在跑 5.1GB、100% CPU，说明模型正在加载、不是服务坏了），等加载完重试一次即正常回复（30.2 秒）。教训不变：第一次 /chat 若报 model_unavailable，先看 `ollama ps` 确认 7b 是否在加载，在加载就等一会儿重试，不要反复重启服务或重拉模型。
- 验证：/health ok=true、router_mode=live、model_present=true（三模型在列）；/chat 实测“你好，请用一句话介绍你自己”→“你好，我叫Qwen，是来自阿里云的大规模语言模型，很高兴为你服务。”（model=ollama-local，tokens 35/21，耗时 30.2s，$0）；`ollama ps` 见 qwen2.5:7b 845dbda0ea48 在跑（5.1GB，100% CPU）。根盘剩 1.9G。

## 第六十七次换机重起补充（2026-11-27 约 14:42 CST 换机，约 15:16 CST 恢复完成）

- 本次换机时间按本机 boot（2026-11-27 06:42 UTC）计。第 66 次恢复刚在约 14:16 CST 完成（提交 4676e37），约 26 分钟后本机又被换掉，66 次的本地安装与模型全部清零；GitHub 上的提交未受影响。
- 本次无新坑，老步骤一次走通：zstd 这次又没了，开机无 apt 锁进程；按第 14/23/25 次的办法，`dpkg-deb -x` 从本地缓存取回 zstd 1.5.5，全程没走 apt（cogentco 仍在源里，没删——下次如需 apt 仍须按 README 重删，rm + tee 重建或 sed 行内替换，见第 27/52 次）；本地包 sha256 已验 1df9d622…，`zstd -dc` 流式解压到 /usr/local（解压写 `-C /usr/local`，第 53 次的坑没重现），Ollama 0.40.17；useradd 按官方形式一次建对（`useradd -r -s /bin/false -U -m -d /usr/share/ollama ollama`，带 `-m -d`，第 21/31 次的坑没重现）；systemd 服务按官方 unit 重建 + 代理 drop-in（取自 /etc/environment），服务第一次起就 active；0.5b 家目录拷回并 `chown -R ollama:ollama`（`cp -r ~/.ollama/models/* 目标/` 拷内容，第 48 次的 models/models 嵌套坑没重现）。
- 与第 19/20/21/27/31/32/45/46/47/48/49/51/53/54/56/58/60/61/66 次相同：这次 tar 包解出来的 `/usr/local/lib/ollama` 权限直接就是 755（第 22/23/25/28/30/44/50/55/57/59/65 次是 770），llama-server 以 ollama 用户一次跑通（version 0.9.0-dev）；但 770 的教训仍保留——装完先看权限、先以 ollama 用户跑一次 llama-server --version 再往下走，别赌。
- 磁盘时序（第二十次的教训）：开局根盘剩 7.4G，装完 Ollama 后剩 5.6G，7b（4.7G）+ nomic（0.27G）不够；这次在拉模型前先清了 cuda_v12/v13 + vulkan（约 2.4G，清之前核过 /dev/nvidia* 与 /proc/driver/nvidia 均不存在），清后剩 6.3G 再拉，7b 加载正常、/chat 正常，证明删库安全。拉取期间未重启 ollama 服务（第 15 次教训）。
- 模型：qwen2.5:0.5b a8b0c5157701（家目录拷回，397MB）、qwen2.5:7b 845dbda0ea48（4.7GB，重拉，约 27.3 分钟，约 2.0–4.0 MB/s，收尾变慢）、nomic-embed-text 0a109f422b47（274MB，重拉，约 101 秒），digest 与 S2-4 一致；`ollama list` 三模型齐全。注意：7b 的 partial 文件是稀疏文件，看 du 才是真实进度；别因进度条数字就误判卡死、也别中途杀掉重拉。
- 聊天服务：7b 拉完后才起（默认模型已是 7b；7b 未到之前起服务 /chat 会报 503），setsid 形式（第 23 次的教训）。起服务那次 exec 报 output_drain_timeout，是已知情况（第 25 次的教训：server.py 子进程还在跑，不是起失败），/health 当即 ok=true，不用杀它。
- 验证：/health ok=true、router_mode=live、model_present=true（三模型在列）；/chat 实测“你好，请用一句话介绍你自己”→“你好，我叫Qwen，是来自阿里云的大规模语言模型，很高兴为你服务。”（model=ollama-local，tokens 35/21，耗时 56.3s，$0）；`ollama ps` 见 qwen2.5:7b 845dbda0ea48 在跑（5.1GB，100% CPU）。根盘剩 1.9G。

## 第六十八次换机重起补充（2026-11-27 约 16:44 CST 换机，约 17:43 CST 恢复完成）

- 本次换机时间按本机 boot（2026-11-27 08:44 UTC）计。第 67 次恢复刚在约 15:16 CST 完成（提交 44ad3ac），约 1.5 小时后本机又被换掉，67 次的本地安装与模型全部清零；GitHub 上的提交未受影响。
- 本次是接力恢复：上一任恢复子代理 8607b9c8 被取消（未完成、无结果），但它已取得进展——Ollama 0.40.17 已装回、0.5b 已拷回（a8b0c5157701）、7b 已拉到约 1.8G partial；本次从当前状态继续，没从头重装 Ollama（systemd 服务 + 代理 drop-in 均已在，服务 active，`/usr/local/lib/ollama` 权限 755 直接可用）。
- 本次新情况有二：① 本机 Ollama 安装里没有 cuda_v12/v13/vulkan 目录（`/usr/local/lib/ollama` 只有约 40MB 的 CPU 库），“拉模型前先清 2.4G GPU 库”这步本次不适用——清无可清；根盘 4.8G 仍够拉 7b 剩余（约 2.9G）+ nomic（0.27G），直接拉。② 17:05 时根盘剩 6.9G、17:20 时剩 4.8G，约 2.1G 去向已查明：上一任子代理拉 7b 留下的 partial 文件（`sha256-2bada8a74506…-partial` 实占 1.8G，另有 `-partial-0`…`-partial-15` 各 4K）——不是磁盘泄漏，是上一任的拉取进度。续传干净：从 1.8G 续到 4.7G 完成，digest 与 S2-4 一致，未触发第 15 次的续传损坏（那次是拉取中重启服务所致；本次拉取期间未重启 ollama 服务）。
- 模型：qwen2.5:0.5b a8b0c5157701（家目录拷回，397MB）、qwen2.5:7b 845dbda0ea48（4.7GB，续传，09:20:38–09:38:34 UTC，约 18 分钟，约 2.6 MB/s；watcher du 读数：约 9 分钟 3.2G、约 18 分钟完成）、nomic-embed-text 0a109f422b47（274MB，重拉，约 100 秒），digest 与 S2-4 一致；`ollama list` 三模型齐全。注意：7b 的 partial 文件是稀疏文件，看 du 才是真实进度；别因进度条数字就误判卡死、也别中途杀掉重拉。
- 聊天服务：7b 拉完后才起（默认模型已是 7b；7b 未到之前起服务 /chat 会报 503），setsid 形式（第 23 次的教训）。起服务那次 exec 报 output_drain_timeout，是已知情况（第 25 次的教训：server.py 子进程还在跑，不是起失败），/health 当即 ok=true，不用杀它。本次第一次 /chat 一次通过（70.6 秒，未触发第 44 次的冷启动 120 秒超时；第 66 次曾在 120 秒报 model_unavailable，本次没重现），model_unavailable 的教训仍保留——若报该错，先看 `ollama ps` 确认 7b 是否在加载，在加载就等一会儿重试，不要反复重启服务或重拉模型。
- 验证：/health ok=true、router_mode=live、model_present=true（三模型在列）；/chat 实测“你好，请用一句话介绍你自己”→“你好，我叫Qwen，是来自阿里云的大规模语言模型，很高兴为你服务。”（model=ollama-local，tokens 35/21，耗时 70.6s，$0）；`ollama ps` 见 qwen2.5:7b 845dbda0ea48 在跑（5.1GB，100% CPU）。根盘剩 1.9G。

## 第六十九次换机重起补充（2026-11-27 约 18:41 CST 换机，约 19:16 CST 恢复完成）

- 本次换机时间按本机 boot（2026-11-27 10:41 UTC）计。第 68 次恢复刚在约 17:43 CST 完成（提交 ab8a17d），约 1 小时后本机又被换掉，68 次的本地安装与模型全部清零；GitHub 上的提交未受影响。
- 本次无新坑，老步骤一次走通：zstd 这次又没了，开机有 os-intent 重放进程（apt-get update）在占 apt/dpkg 锁，不要杀它；按第 14/23/25 次的办法，`dpkg-deb -x` 从本地缓存取回 zstd 1.5.5，全程没走 apt；cogentco 仍在源里，没删——下次如需 apt 仍须按 README 重删（rm + tee 重建或 sed 行内替换，见第 27/52 次）；本地包 sha256 已验 1df9d622…，`zstd -dc` 流式解压到 /usr/local（第 53 次的坑没重现：解压写 `-C /usr/local`，解完先 `ls /usr/local/bin/ollama` 核对位置），Ollama 0.40.17；useradd 按官方形式一次建对（`useradd -r -s /bin/false -U -m -d /usr/share/ollama ollama`，带 `-m -d`，另加 video/render 组，第 21/31 次的坑没重现）；systemd 服务按官方 unit 重建 + 代理 drop-in（取自 /etc/environment），服务第一次起就 active；0.5b 家目录拷回并 `chown -R ollama:ollama`（`cp -a ~/.ollama/models/. 目标/` 拷内容，第 48 次的 models/models 嵌套坑没重现）。
- 与第 19/20/21/27/31/32/45/46/47/48/49/51/53/54/56/58/60/61/62/63/64/66/67/68 次相同：这次 tar 包解出来的 `/usr/local/lib/ollama` 权限直接就是 755（第 22/23/25/28/30/44/50/55/57/59/65 次是 770），llama-server 以 ollama 用户一次跑通（version 0.9.0-dev）；但 770 的教训仍保留——装完先看权限、先以 ollama 用户跑一次 llama-server --version 再往下走，别赌。
- 磁盘时序（第二十次的教训）：开局根盘剩 7.4G，装完 Ollama 后剩 5.3G，7b（4.7G）+ nomic（0.27G）不够；这次在拉模型前先清了 cuda_v12/v13 + vulkan（约 2.4G，清之前核过 /dev/nvidia* 与 /proc/driver/nvidia 均不存在），清后剩 6.9G 再拉，7b 加载正常、/chat 正常，证明删库安全。拉取期间未重启 ollama 服务（第 15 次教训）。注意：本次 ~/.ollama/models 只有 0.5b（380M），7b 没有 partial 可续传，只能从头重拉。
- 模型：qwen2.5:0.5b a8b0c5157701（家目录拷回，397MB）、qwen2.5:7b 845dbda0ea48（4.7GB，从头重拉，10:44–约 11:11 UTC，约 27 分钟：开局约 44 MB/s 突发、随后稳定约 2.6 MB/s，收尾变慢）、nomic-embed-text 0a109f422b47（274MB，重拉，约 2 分钟），digest 与 S2-4 一致；`ollama list` 三模型齐全。注意：7b 的 partial 文件是稀疏文件，看 du 才是真实进度；本次 du 读数（blobs 目录含 0.5b 的 380M：约 10 分钟 2.4G、约 20 分钟 3.9G、约 27 分钟完成）显示拉取匀速约 2.6 MB/s；别因进度条数字就误判卡死、也别中途杀掉重拉。
- 聊天服务：7b 拉完后才起（默认模型已是 7b；7b 未到之前起服务 /chat 会报 503），setsid 形式（第 23 次的教训）。起服务那次 exec 报 output_drain_timeout，是已知情况（第 25 次的教训：server.py 子进程还在跑，不是起失败），/health 当即 ok=true，不用杀它。本次第一次 /chat 一次通过（63.3 秒，未触发第 44 次的冷启动 120 秒超时），model_unavailable 的教训仍保留——若报该错，先看 `ollama ps` 确认 7b 是否在加载，在加载就等一会儿重试，不要反复重启服务或重拉模型。
- 验证：/health ok=true、router_mode=live、model_present=true（三模型在列）；/chat 实测“你好，请用一句话介绍你自己”→“你好，我叫Qwen，是来自阿里云的大规模语言模型，很高兴为你服务。”（model=ollama-local，tokens 35/21，耗时 63.3s，$0）；`ollama ps` 见 qwen2.5:7b 845dbda0ea48 在跑（5.1GB，100% CPU）。根盘剩 1.9G。

## 第七十二次换机重起补充（2026-11-27 约 20:47 CST 换机，约 21:49 CST 恢复完成）

- 编号依据：`git log --oneline --grep=换机恢复` 核对，仓库里最新提交仍是第 69 次（f5831b4，19:16 完成）；其后 20:11 轮与 20:41 轮各派过一个恢复子代理（分别称第 70 次、第 71 次），两个都被取消、无完成记录、无日志、无提交。本次换机时间按本机 boot（2026-11-27 12:47:28 UTC）计，即第 72 台机器；70、71 次无据可写，不编。
- 本次新坑（cp 嵌套换了个触发方式）：服务先起、已在 /usr/share/ollama/.ollama 下建好空 models 目录后，再 `cp -a ~/.ollama/models /usr/share/ollama/.ollama/models` 会把源目录整个拷进已存在的目标里，变成 models/models 嵌套，`ollama list` 为空（第 48/66 次的嵌套坑是 cp 用法问题，本次是目标目录已被服务预建）。修法：把 models/models 下的 blobs/manifests/manifests-v2/metadata 内容上移一层、删掉空嵌套目录，再 `systemctl restart ollama`（当时未在拉模型，重启安全），`ollama list` 见到 0.5b 才算完。教训：拷模型前先看目标目录是否已存在；已存在就用拷内容方式（`cp -a ~/.ollama/models/. 目标/` 或 `cp -r ~/.ollama/models/* 目标/`），不要整目录拷。
- 其余老步骤一次走通：zstd 1.5.5 已装、开机无 apt 锁进程，全程没走 apt（cogentco 仍在源里，没删——下次如需 apt 仍须按 README 重删，rm + tee 重建或 sed 行内替换，见第 27/52 次）；本地包 sha256 已验 1df9d622…，`zstd -dc` 流式解压到 /usr/local（解压写 `-C /usr/local`，第 53 次的坑没重现），Ollama 0.40.17；useradd 按官方形式一次建对（`useradd -r -s /bin/false -U -m -d /usr/share/ollama ollama`，带 `-m -d`，另加 video/render 组，第 21/31 次的坑没重现）；systemd 服务按官方 unit 重建 + 代理 drop-in（取自 /etc/environment），服务第一次起就 active；0.5b 家目录拷回并 `chown -R ollama:ollama`（修完嵌套后，`ollama list` 见 a8b0c5157701）。
- 与第 19/20/21/27/31/32/45/46/47/48/49/51/53/54/56/58/60/61/62/63/64/66/67/68/69 次相同：这次 tar 包解出来的 `/usr/local/lib/ollama` 权限直接就是 755（第 22/23/25/28/30/44/50/55/57/59/65 次是 770），llama-server 以 ollama 用户一次跑通（version 0.9.0-dev）；但 770 的教训仍保留——装完先看权限、先以 ollama 用户跑一次 llama-server --version 再往下走，别赌。
- 磁盘时序（第二十次的教训）：开局根盘剩 6.9G，装完 Ollama 后剩 5.0G，7b（4.7G）+ nomic（0.27G）不够；这次在拉模型前先清了 cuda_v12/v13 + vulkan（约 2.4G，清之前核过 /dev/nvidia* 与 /proc/driver/nvidia 均不存在），清后剩 6.6G 再拉，7b 加载正常、/chat 正常，证明删库安全。拉取期间未重启 ollama 服务（第 15 次教训）。注意：本次 ~/.ollama/models 只有 0.5b（380M），7b 没有 partial 可续传，只能从头重拉。
- 模型：qwen2.5:0.5b a8b0c5157701（家目录拷回，397MB）、qwen2.5:7b 845dbda0ea48（4.7GB，从头重拉，13:18–约 13:44 UTC，约 26 分钟：开局约 3.0 MB/s、约 7 分钟 32%（1.5G）、约 16 分钟 70%（3.3G）、收尾变慢）、nomic-embed-text 0a109f422b47（274MB，重拉，约 95 秒），digest 与 S2-4 一致；`ollama list` 三模型齐全。注意：7b 的 partial 文件是稀疏文件，看 du 才是真实进度；别因进度条数字就误判卡死、也别中途杀掉重拉。
- 聊天服务：7b 拉完后才起（默认模型已是 7b；7b 未到之前起服务 /chat 会报 503），setsid 形式（第 23 次的教训）。起服务那次 exec 报 output_drain_timeout，是已知情况（第 25 次的教训：server.py 子进程还在跑，不是起失败），/health 当即 ok=true，不用杀它。本次第一次 /chat 一次通过，但耗时 119.3 秒，比最近几轮（56–70 秒）明显慢，未触发第 44 次的冷启动 120 秒超时（险些超时）；model_unavailable 的教训仍保留——若报该错，先看 `ollama ps` 确认 7b 是否在加载，在加载就等一会儿重试，不要反复重启服务或重拉模型。
- 验证：/health ok=true、router_mode=live、model_present=true（三模型在列）；/chat 实测“你好，请用一句话介绍你自己”→“你好，我叫Qwen，是来自阿里云的大规模语言模型。”（model=ollama-local，tokens 35/17，耗时 119.3s，$0）；`ollama ps` 见 qwen2.5:7b 845dbda0ea48 在跑（5.1GB，100% CPU）。根盘剩 1.9G。

## 第七十三次换机重起补充（2026-11-27 约 23:13 CST 换机，约 23:49 CST 恢复完成）

- 编号依据：`git log` 核对，仓库里最新提交仍是第 72 次（093ce5e，21:49 完成）；其后无 70/71 之外的编号缺口（70、71 次无对应提交，见第 72 次记录）。本次换机时间按本机 boot（2026-11-27 15:13:11 UTC）计，即第 73 台机器。
- 本次新情况：家目录 `~/.ollama/models` 属 root:nogroup（drwxr-s---），`sudo -u ollama cp` 拷 0.5b 报 Permission denied（第 72 次的嵌套坑是另一回事）；另注意以 ollama 用户跑 `cp -a ~/.ollama/models/.` 时 `~` 会展开成 /usr/share/ollama，不是 /home/hatch。修法：`sudo cp -a /home/hatch/.ollama/models/. /usr/share/ollama/.ollama/models/` 再 `chown -R ollama:ollama`，`ollama list` 见到 0.5b 才算完。教训：拷模型一律用绝对路径 + sudo 拷 + chown，别用 `~`、别以 ollama 用户直接拷家目录文件。
- 其余老步骤一次走通：zstd 这次又没了，开机有 os-intent 重放进程（apt-get update，pid 949）在占 apt/dpkg 锁，不要杀它；按第 14/23/25 次的办法，`dpkg-deb -x` 从本地缓存取回 zstd 1.5.5，全程没走 apt（cogentco 仍在源里，没删——下次如需 apt 仍须按 README 重删，rm + tee 重建或 sed 行内替换，见第 27/52 次）；本地包 sha256 已验 1df9d622…，`zstd -dc` 流式解压到 /usr/local（解压写 `-C /usr/local`，第 53 次的坑没重现），Ollama 0.40.17；useradd 按官方形式一次建对（`useradd -r -s /bin/false -U -m -d /usr/share/ollama ollama`，带 `-m -d`，另加 video/render 组，第 21/31 次的坑没重现）；systemd 服务按官方 unit 重建 + 代理 drop-in（取自 /etc/environment），服务第一次起就 active；0.5b 家目录拷回并 `chown -R ollama:ollama`（见上条）。
- 与第 19/20/21/27/31/32/45/46/47/48/49/51/53/54/56/58/60/61/62/63/64/66/67/68/69/72 次相同：这次 tar 包解出来的 `/usr/local/lib/ollama` 权限直接就是 755（第 22/23/25/28/30/44/50/55/57/59/65 次是 770），llama-server 以 ollama 用户一次跑通（version 0.9.0-dev）；但 770 的教训仍保留——装完先看权限、先以 ollama 用户跑一次 llama-server --version 再往下走，别赌。
- 磁盘时序（第二十次的教训）：开局根盘剩 7.4G，装完 Ollama 后剩 5.7G，7b（4.7G）+ nomic（0.27G）不够；这次在拉模型前先清了 cuda_v12/v13 + vulkan（约 2.4G，清之前核过 /dev/nvidia* 与 /proc/driver/nvidia 均不存在），清后剩 7.1G 再拉，7b 加载正常、/chat 正常，证明删库安全。拉取期间未重启 ollama 服务（第 15 次教训）。注意：本次 ~/.ollama/models 只有 0.5b（380M），7b 没有 partial 可续传，只能从头重拉。
- 模型：qwen2.5:0.5b a8b0c5157701（家目录拷回，397MB）、qwen2.5:7b 845dbda0ea48（4.7GB，从头重拉，15:19:12–15:46:08 UTC，26 分 56 秒：约 2.5 分钟 855M、约 6.5 分钟 1.7G、约 11 分钟 2.5G、约 15 分钟 3.1G、约 19 分钟 3.7G、约 23 分钟 4.3G，收尾变慢）、nomic-embed-text 0a109f422b47（274MB，重拉，15:46:11–15:47:55 UTC，1 分 44 秒），digest 与 S2-4 一致；`ollama list` 三模型齐全。注意：7b 的 partial 文件是稀疏文件，看 du 才是真实进度；别因进度条数字就误判卡死、也别中途杀掉重拉。
- 聊天服务：7b 拉完后才起（默认模型已是 7b；7b 未到之前起服务 /chat 会报 503），setsid 形式（第 23 次的教训）。起服务那次 exec 报 output_drain_timeout，是已知情况（第 25 次的教训：server.py 子进程还在跑，不是起失败），/health 当即 ok=true，不用杀它。本次第一次 /chat 一次通过（55.2 秒，未触发第 44 次的冷启动 120 秒超时），model_unavailable 的教训仍保留——若报该错，先看 `ollama ps` 确认 7b 是否在加载，在加载就等一会儿重试，不要反复重启服务或重拉模型。
- 验证：/health ok=true、router_mode=live、model_present=true（三模型在列）；/chat 实测“你好，请用一句话介绍你自己”→“你好，我叫Qwen，是来自阿里云的大规模语言模型。”（model=ollama-local，tokens 35/17，耗时 55.2s，$0）；`ollama ps` 见 qwen2.5:7b 845dbda0ea48 在跑（5.1GB，100% CPU）。根盘剩 2.0G。

## 第七十四次换机重起补充（2026-11-28 约 01:09 CST 换机，约 01:51 CST 恢复完成）

- 编号依据：`git log` 核对，仓库里最新提交仍是第 73 次（671259d，23:49 完成）；其后无编号缺口。本次换机时间按本机 boot（2026-11-27 17:09:37 UTC）计，即第 74 台机器。
- 本次新情况有二：① zstd 这次已装（/usr/bin/zstd），开机无 apt 锁进程，全程没走 apt、没用 `dpkg-deb -x` 取回；cogentco 仍在源里，没删——下次如需 apt 仍须按 README 重删（rm + tee 重建或 sed 行内替换，见第 27/52 次）。② 这次 tar 包解出来的 `/usr/local/lib/ollama` 权限又是 770（第 73 次是 755），起服务前 `chmod 755` 修掉，之后 ollama 用户跑 llama-server --version（0.9.0-dev）一次通过。教训不变：每次装完先看权限、先以 ollama 用户跑一次 llama-server --version 再往下走，别赌。
- 其余老步骤一次走通：本地包 sha256 已验 1df9d622…，`zstd -dc` 流式解压到 /usr/local（解压写 `-C /usr/local`，第 53 次的坑没重现），Ollama 0.40.17；useradd 按官方形式一次建对（`useradd -r -s /bin/false -U -m -d /usr/share/ollama ollama`，带 `-m -d`，另加 video/render 组，第 21/31 次的坑没重现）；systemd 服务按官方 unit 重建 + 代理 drop-in（取自 /etc/environment），服务第一次起就 active；0.5b 家目录拷回并 `chown -R ollama:ollama`（绝对路径 `cp -a /home/hatch/.ollama/models/. 目标/` 拷内容，服务已预建空 models 目录、未触发第 72 次的 models/models 嵌套坑）。
- 磁盘时序（第二十次的教训）：开局根盘剩 7.0G，装完 Ollama 后剩 5.3G，拷 0.5b 后剩 4.7G，7b（4.7G）+ nomic（0.27G）不够；这次在拉模型前先清了 cuda_v12/v13 + vulkan（约 2.4G，清之前核过 /dev/nvidia* 与 /proc/driver/nvidia 均不存在），清后剩 6.6G 再拉，7b 加载正常、/chat 正常，证明删库安全。拉取期间未重启 ollama 服务（第 15 次教训）。注意：本次 ~/.ollama/models 只有 0.5b（380M），7b 没有 partial 可续传，只能从头重拉。
- 模型：qwen2.5:0.5b a8b0c5157701（家目录拷回，397MB）、qwen2.5:7b 845dbda0ea48（4.7GB，从头重拉，约 17:20–17:46 UTC，约 26 分钟：开局约 21 MB/s 突发、随后约 2.5–2.8 MB/s，收尾变慢；du 读数：约 4 分钟 7b 实占 1.1G、约 6 分钟 1.5G、约 8 分钟 1.8G、约 16 分钟 3.0G、约 24 分钟 4.2G）、nomic-embed-text 0a109f422b47（274MB，重拉，约 17:46–17:48 UTC，约 2 分钟），digest 与 S2-4 一致；`ollama list` 三模型齐全。注意：7b 的 partial 文件是稀疏文件，看 du 才是真实进度；别因进度条数字就误判卡死、也别中途杀掉重拉。
- 聊天服务：7b 拉完后才起（默认模型已是 7b；7b 未到之前起服务 /chat 会报 503），setsid 形式（第 23 次的教训）。起服务那次 exec 报 output_drain_timeout，是已知情况（第 25 次的教训：server.py 子进程还在跑，不是起失败），/health 当即 ok=true，不用杀它。本次第一次 /chat 一次通过（41.6 秒，比最近几轮 55–119 秒都快，未触发第 44 次的冷启动 120 秒超时），model_unavailable 的教训仍保留——若报该错，先看 `ollama ps` 确认 7b 是否在加载，在加载就等一会儿重试，不要反复重启服务或重拉模型。
- 验证：/health ok=true、router_mode=live、model_present=true（三模型在列）；/chat 实测“你好，请用一句话介绍你自己”→“你好，我叫Qwen，是来自阿里云的大规模语言模型。”（model=ollama-local，tokens 35/17，耗时 41.6s，$0）；`ollama ps` 见 qwen2.5:7b 845dbda0ea48 在跑（5.1GB，100% CPU）。根盘剩 1.9G。
## 第七十五次换机重起补充（2026-11-28 约 03:19 CST 换机，约 04:34 CST 恢复完成）

- 编号依据：`git log` 核对，仓库里最新提交仍是第 74 次（b29e07a，01:51 完成）；其后无编号缺口。本次换机时间按本机 boot（2026-11-27 19:19:54 UTC）计，即第 75 台机器。
- 本次新情况有二：① zstd 这次已装（/usr/bin/zstd 1.5.5），开机无 apt 锁进程，全程没走 apt、没用 `dpkg-deb -x` 取回；cogentco 仍在源里，没删——下次如需 apt 仍须按 README 重删（rm + tee 重建或 sed 行内替换，见第 27/52 次）。② 这次 tar 包解出来的 `/usr/local/lib/ollama` 权限又是 770（第 74 次也是 770），起服务前 `chmod 755` 修掉，之后 ollama 用户跑 llama-server --version（0.9.0-dev）一次通过。教训不变：每次装完先看权限、先以 ollama 用户跑一次 llama-server --version 再往下走，别赌。
- 其余老步骤一次走通：本地包 sha256 已验 1df9d622…，`zstd -dc` 流式解压到 /usr/local（解压写 `-C /usr/local`，第 53 次的坑没重现），Ollama 0.40.17；useradd 按官方形式一次建对（`useradd -r -s /bin/false -U -m -d /usr/share/ollama ollama`，带 `-m -d`，另加 video/render 组，第 21/31 次的坑没重现）；systemd 服务按官方 unit 重建 + 代理 drop-in（取自 /etc/environment），服务第一次起就 active；0.5b 家目录拷回并 `chown -R ollama:ollama`（绝对路径 `cp -a /home/hatch/.ollama/models/. 目标/` 拷内容，服务已预建空 models 目录、未触发第 72 次的 models/models 嵌套坑）。
- 磁盘时序（第二十次的教训）：开局根盘剩 6.9G，装完 Ollama 后剩 5.0G，拷 0.5b 后剩 4.7G，7b（4.7G）+ nomic（0.27G）不够；这次在拉模型前先清了 cuda_v12/v13 + vulkan（约 2.4G，清之前核过 /dev/nvidia* 与 /proc/driver/nvidia 均不存在），清后剩 6.5G 再拉，7b 加载正常、/chat 正常，证明删库安全。拉取期间未重启 ollama 服务（第 15 次教训）。注意：本次 ~/.ollama/models 只有 0.5b（380M），7b 没有 partial 可续传，只能从头重拉。
- 模型：qwen2.5:0.5b a8b0c5157701（家目录拷回，397MB）、qwen2.5:7b 845dbda0ea48（4.7GB，从头重拉，20:01:44–约 20:29:30 UTC，约 28 分钟：du 读数约 4 分钟 7b 实占 0.7G、约 6 分钟 1.0G、约 8 分钟 1.4G、约 10 分钟 1.8G、约 12 分钟 2.2G、约 14 分钟 2.5G、约 16 分钟 2.8G、约 18 分钟 3.1G、约 20 分钟 3.4G、约 22 分钟 3.7G、约 24 分钟 4.0G、约 26 分钟 4.3G，收尾变慢）、nomic-embed-text 0a109f422b47（274MB，重拉，20:31:01–约 20:32:33 UTC，约 1.5 分钟），digest 与 S2-4 一致；`ollama list` 三模型齐全。注意：7b 的 partial 文件是稀疏文件，看 du 才是真实进度；别因进度条数字就误判卡死、也别中途杀掉重拉。另：`pgrep -f "ollama pull"` 会匹配到执行命令自身的 shell（命令行里含拉取命令），拉完后仍误报 PULL_RUNNING——第 51 次 watcher 的教训重现，判拉取是否结束须看日志 success 或 `ollama list`，别只信 pgrep -f。
- 聊天服务：7b 拉完后才起（默认模型已是 7b；7b 未到之前起服务 /chat 会报 503），setsid 形式（第 23 次的教训）。起服务那次 exec 报 output_drain_timeout，是已知情况（第 25 次的教训：server.py 子进程还在跑，不是起失败），/health 当即 ok=true，不用杀它。本次第一次 /chat 一次通过（63.1 秒，未触发第 44 次的冷启动 120 秒超时），model_unavailable 的教训仍保留——若报该错，先看 `ollama ps` 确认 7b 是否在加载，在加载就等一会儿重试，不要反复重启服务或重拉模型。
- 验证：/health ok=true、router_mode=live、model_present=true（三模型在列）；/chat 实测“你好，请用一句话介绍你自己”→“你好，我叫Qwen，是来自阿里云的大规模语言模型，很高兴为你服务。”（model=ollama-local，tokens 35/21，耗时 63.1s，$0）；`ollama ps` 见 qwen2.5:7b 845dbda0ea48 在跑（5.1GB，100% CPU）。根盘剩 1.9G。

## 第七十六次换机重起补充（2026-11-28 约 05:05 CST 换机，约 06:02 CST 恢复完成）

- 编号依据：`git log` 核对，仓库里最新提交仍是第 75 次（edfda42，04:34 完成）；其后无编号缺口。本次换机时间按本机 boot（2026-11-27 21:05:53 UTC）计，即第 76 台机器。
- 本次是接力恢复：上一任恢复子代理（43dee124）约 05:41 被取消、无结果，但它留下的进程还在跑——Ollama 已装好（0.40.17）、serve 在跑（PID 8237，21:30 UTC 起）、7b 拉取进行中（PID 8342，21:30 UTC 起）、0.5b 已在列。本次接力没有重做、没有 kill 拉取进程、没有重启服务，只盯日志等 7b 拉完，再拉 nomic、起聊天服务、验证、记档。
- 本次新情况：接力时 7b 已拉到 62%（2.9GB，约 2.8 MB/s）；zstd、cogentco、/usr/local/lib/ollama 权限、cuda 库均未动——上一任已处理好（/usr/local/lib/ollama 只有 35M，本机没有 cuda_v12/v13/vulkan 目录，不用清那一步；cogentco 仍在源里，全程没走 apt所以没删——下次如需 apt 仍须按 README 重删，rm + tee 重建或 sed 行内替换，见第 27/52 次）。
- 小插曲：起服务那次 exec 的 `tail -5 server.log` 因主 shell 没 cd，读到的是 /home/hatch/server.log（2026-11-23 留下的旧文件，第 23 次那个坑的遗留），里面只有旧报错行，容易误判服务没起来；实际 jarvis-chat/server.log 写的是 listening，/health 当即 ok。教训：核服务状态只看 /health 与 jarvis-chat/server.log，别 tail 错目录的旧日志。
- 磁盘时序（第二十次的教训）：接力时根盘剩 3.8G，7b 余量约 1.8G + nomic 0.27G 刚好够；拉完 7b 后剩 2.2G，拉完 nomic 后剩 1.9G，全程未触发 ENOSPC。本次没清任何东西（无 cuda 库可清）。
- 模型：qwen2.5:0.5b a8b0c5157701（上一任已备好，397MB）、qwen2.5:7b 845dbda0ea48（4.7GB，上一任 21:30 UTC 起拉、21:57:44 UTC 出现 success，约 28 分钟：约 21:46 时 62%、21:48 时 69%、21:53 时 85%，收尾变慢）、nomic-embed-text 0a109f422b47（274MB，21:57:35–21:59:17 UTC，约 1 分 42 秒），digest 与 S2-4 一致；`ollama list` 三模型齐全。注意：7b 的 partial 文件是稀疏文件，看 du 才是真实进度；别因进度条数字就误判卡死、也别中途杀掉重拉。
- 聊天服务：7b 拉完后才起（默认模型已是 7b；7b 未到之前起服务 /chat 会报 503），setsid 形式（第 23 次的教训）。起服务那次 exec 报 output_drain_timeout，是已知情况（第 25 次的教训：server.py 子进程还在跑，不是起失败），/health 当即 ok=true，不用杀它。本次第一次 /chat 一次通过（59 秒，未触发第 44 次的冷启动 120 秒超时），model_unavailable 的教训仍保留——若报该错，先看 `ollama ps` 确认 7b 是否在加载，在加载就等一会儿重试，不要反复重启服务或重拉模型。
- 验证：/health ok=true、router_mode=live、model_present=true（三模型在列）；/chat 实测“你好，请用一句话介绍你自己”→“你好，我叫Qwen，是来自阿里云的大规模语言模型，很高兴为你服务。”（model=ollama-local，tokens 35/21，耗时 59s，$0）；`ollama ps` 见 qwen2.5:7b 845dbda0ea48 在跑（5.1GB，100% CPU）。根盘剩 1.9G。

## 第七十七次换机重起补充（2026-11-28 约 07:10 CST 换机，约 07:52 CST 恢复完成）

- 编号依据：`git log` 核对，仓库里最新提交仍是第 76 次（4b2cad4，06:02 完成）；其后无编号缺口。本次换机时间按本机 boot（2026-11-27 23:10:02 UTC）计，即第 77 台机器。
- 本次新情况：zstd 这次没装，而且本地 apt 缓存是空的（/var/cache/apt/archives 里只有 lock/partial，没有 zstd deb 可供 `dpkg-deb -x` 取回）——第 14/23/25 次的老办法走不通。开机无 apt 锁进程，改走 apt：cogentco 按第 27 次的办法 rm + tee 重建（只留 azure，备份 ubuntu.sources.bak-cogentco），apt-get update 19 秒通过，再 apt-get install -y zstd 1.5.5，全程约 25 秒。教训：zstd 缺失时先看一眼缓存里有没有 deb，没有就直接走 apt（先删 cogentco），别在空缓存上反复试 dpkg-deb。
- 其余老步骤一次走通：本地包 sha256 已验 1df9d622…，`zstd -dc` 流式解压到 /usr/local（解压写 `-C /usr/local`，第 53 次的坑没重现，解完先 `ls /usr/local/bin/ollama` 核对位置），Ollama 0.40.17；useradd 按官方形式一次建对（`useradd -r -s /bin/false -U -m -d /usr/share/ollama ollama`，带 `-m -d`，第 21/31 次的坑没重现），事后补加 video/render 组（建用户时漏加，`usermod -aG video,render ollama` 补上，服务不受影响）；systemd 服务 + 代理 drop-in（取自 /etc/environment），服务第一次起就 active；0.5b 家目录拷回并 `chown -R ollama:ollama`（绝对路径 `cp -a /home/hatch/.ollama/models/. 目标/` 拷内容，服务已预建空 models 目录、未触发第 72 次的 models/models 嵌套坑）。
- 与第 22/23/25/28/30/44/50/55/74/75 次相同：这次 tar 包解出来的 `/usr/local/lib/ollama` 权限又是 770（第 73/76 次是 755），起服务前 `chmod 755` 修掉，之后 ollama 用户跑 llama-server --version（0.9.0-dev）一次通过。教训不变：每次装完先看权限、先以 ollama 用户跑一次 llama-server --version 再往下走，别赌。
- 磁盘时序（第二十次的教训）：开局根盘剩 7.5G（全新机），装完 Ollama 后剩 5.5G，拷 0.5b 后剩 7.4G（overlay 记账抖动，第 28 次已有记录，拉模型前以最近一次 df 为准）；这次在拉模型前先清了 cuda_v12/v13 + vulkan（约 2.4G，清之前核过 /dev/nvidia* 与 /proc/driver/nvidia 均不存在），清后剩 7.0G 再拉，7b 加载正常、/chat 正常，证明删库安全。拉取期间未重启 ollama 服务（第 15 次教训）。拉完 7b 后剩 2.4G，拉完 nomic 后剩 2.2G，全程未触发 ENOSPC。
- 模型：qwen2.5:0.5b a8b0c5157701（家目录拷回，397MB）、qwen2.5:7b 845dbda0ea48（4.7GB，从头重拉，23:20:57–23:48:15 UTC，约 27 分钟，约 2.9 MB/s 起步、收尾变慢）、nomic-embed-text 0a109f422b47（274MB，重拉，23:48:18–23:49:59 UTC，约 1 分 41 秒），digest 与 S2-4 一致；`ollama list` 三模型齐全。注意：7b 的 partial 文件是稀疏文件，看 du 才是真实进度；别因进度条数字就误判卡死、也别中途杀掉重拉。
- 聊天服务：7b 拉完后才起（默认模型已是 7b；7b 未到之前起服务 /chat 会报 503），setsid 形式（第 23 次的教训）。起服务那次 exec 报 output_drain_timeout，是已知情况（第 25 次的教训：server.py 子进程还在跑，不是起失败），/health 当即 ok=true，不用杀它。本次第一次 /chat 一次通过（41.3 秒，是历次最快的一次，未触发第 44 次的冷启动 120 秒超时），model_unavailable 的教训仍保留——若报该错，先看 `ollama ps` 确认 7b 是否在加载，在加载就等一会儿重试，不要反复重启服务或重拉模型。
- 验证：/health ok=true、router_mode=live、model_present=true（三模型在列）；/chat 实测“你好，请用一句话介绍你自己”→“你好，我叫Qwen，是来自阿里云的大规模语言模型，很高兴为你服务。”（model=ollama-local，tokens 35/21，耗时 41.3s，$0）；`ollama ps` 见 qwen2.5:7b 845dbda0ea48 在跑（5.1GB，100% CPU）。根盘剩 2.1G。

## 第七十八次换机重起补充（2026-11-28 约 09:34 CST 换机，约 10:49 CST 恢复完成）

- 编号依据：`git log` 核对，仓库里最新提交仍是第 77 次（961eb01，07:52 完成）；其后无编号缺口。本次换机时间按本机 boot（2026-11-28 01:34:09 UTC）计，即第 78 台机器。
- 本次新情况有二：① zstd 这次已装（/usr/bin/zstd 1.5.5），开机无 apt 锁进程，全程没走 apt、没用 `dpkg-deb -x` 取回；cogentco 仍在源里，没删——下次如需 apt 仍须按 README 重删（rm + tee 重建或 sed 行内替换，见第 27/52 次）。② 这次 tar 包解出来的 `/usr/local/lib/ollama` 权限又是 770（第 74/75 次也是 770），起服务前 `chmod 755` 修掉，之后 ollama 用户跑 llama-server --version（0.9.0-dev）一次通过。教训不变：每次装完先看权限、先以 ollama 用户跑一次 llama-server --version 再往下走，别赌。
- 其余老步骤一次走通：本地包 sha256 已验 1df9d622…，`zstd -dc` 流式解压到 /usr/local（02:16:33–02:16:54 UTC，21 秒，解压写 `-C /usr/local`，第 53 次的坑没重现），Ollama 0.40.17；useradd 按官方形式一次建对（`useradd -r -s /bin/false -U -m -d /usr/share/ollama ollama`，带 `-m -d`，第 21/31 次的坑没重现），另加 video/render 组；systemd 服务 + 代理 drop-in（取自 /etc/environment），服务第一次起就 active；0.5b 家目录拷回并 `chown -R ollama:ollama`（绝对路径 `cp -a /home/hatch/.ollama/models/. 目标/` 拷内容，服务已预建空 models 目录、未触发第 72 次的 models/models 嵌套坑）。
- 磁盘时序（第二十次的教训）：开局根盘剩 6.9G，装完 Ollama 后剩 5.1G，拷 0.5b 后剩 5.0G，7b（4.7G）+ nomic（0.27G）不够；这次在拉模型前先清了 cuda_v12/v13 + vulkan（约 2.4G，清之前核过 /dev/nvidia* 与 /proc/driver/nvidia 均不存在），清后剩 6.6G 再拉，7b 加载正常、/chat 正常，证明删库安全。拉取期间未重启 ollama 服务（第 15 次教训）。拉完 7b 后剩 2.5G，拉完 nomic 后剩 2.0G，全程未触发 ENOSPC。
- 模型：qwen2.5:0.5b a8b0c5157701（家目录拷回，397MB）、qwen2.5:7b 845dbda0ea48（4.7GB，从头重拉，02:17:24–02:46:11 UTC，28 分 47 秒：约 4 分钟 blobs 实占 1.3G、约 11 分钟 2.3G、约 19 分钟 3.5G、约 26 分钟 4.5G，收尾变慢）、nomic-embed-text 0a109f422b47（274MB，重拉，02:46:15–02:47:59 UTC，1 分 44 秒），digest 与 S2-4 一致；`ollama list` 三模型齐全。注意：7b 的 partial 文件是稀疏文件，看 du 才是真实进度；别因进度条数字就误判卡死、也别中途杀掉重拉。
- 聊天服务：7b 拉完后才起（默认模型已是 7b；7b 未到之前起服务 /chat 会报 503），setsid 形式（第 23 次的教训）。起服务那次 exec 报 output_drain_timeout，是已知情况（第 25 次的教训：server.py 子进程还在跑，不是起失败），/health 当即 ok=true，不用杀它。本次第一次 /chat 一次通过（71.4 秒，未触发第 44 次的冷启动 120 秒超时），model_unavailable 的教训仍保留——若报该错，先看 `ollama ps` 确认 7b 是否在加载，在加载就等一会儿重试，不要反复重启服务或重拉模型。
- 验证：/health ok=true、router_mode=live、model_present=true（三模型在列）；/chat 实测“你好，请用一句话介绍你自己”→“你好，我叫Qwen，是来自阿里云的大规模语言模型，很高兴为你服务。”（model=ollama-local，tokens 35/21，耗时 71.4s，$0）；`ollama ps` 见 qwen2.5:7b 845dbda0ea48 在跑（5.1GB，100% CPU）。根盘剩 2.0G。

## 第七十九次换机重起补充（2026-11-28 约 11:19 CST 换机，约 12:08 CST 恢复完成）

- 编号依据：`git log` 核对，仓库里最新提交仍是第 78 次（6ba5450，10:49 完成）；其后无编号缺口。本次换机时间按本机 boot（2026-11-28 03:19 UTC）计，即第 79 台机器。
- 本次新情况：zstd 这次已装（/usr/bin/zstd 1.5.5），开机无 apt 锁进程，全程没走 apt、没用 `dpkg-deb -x` 取回；cogentco 仍在源里，没删——下次如需 apt 仍须按 README 重删（rm + tee 重建或 sed 行内替换，见第 27/52 次）。
- 与第 22/23/25/28/30/44/50/55/74/75/77/78 次相同：这次 tar 包解出来的 `/usr/local/lib/ollama` 权限又是 770（第 73/76 次是 755），起服务前 `chmod 755` 修掉，之后 ollama 用户跑 llama-server --version（0.9.0-dev）一次通过。教训不变：每次装完先看权限、先以 ollama 用户跑一次 llama-server --version 再往下走，别赌。
- 其余老步骤一次走通：本地包 sha256 已验 1df9d622…，`zstd -dc` 流式解压到 /usr/local（03:34:41–03:34:59 UTC，18 秒，解压写 `-C /usr/local`，第 53 次的坑没重现），Ollama 0.40.17；useradd 按官方形式一次建对（`useradd -r -s /bin/false -U -m -d /usr/share/ollama ollama`，带 `-m -d`，第 21/31 次的坑没重现），另加 video/render 组；systemd 服务 + 代理 drop-in（取自 /etc/environment），服务第一次起就 active；0.5b 家目录拷回并 `chown -R ollama:ollama`（绝对路径 `cp -a /home/hatch/.ollama/models/. 目标/` 拷内容，服务已预建空 models 目录、未触发第 72 次的 models/models 嵌套坑）。
- 磁盘时序（第二十次的教训）：开局根盘剩 6.9G，装完 Ollama 后剩 5.1G，拷 0.5b 后剩 4.8G，7b（4.7G）+ nomic（0.27G）不够；这次在拉模型前先清了 cuda_v12/v13 + vulkan（约 2.4G，清之前核过 /dev/nvidia* 与 /proc/driver/nvidia 均不存在），清后剩 6.6G 再拉，7b 加载正常、/chat 正常，证明删库安全。拉取期间未重启 ollama 服务（第 15 次教训）。拉完 7b 后剩 2.1G，拉完 nomic 后剩 1.9G，全程未触发 ENOSPC。
- 模型：qwen2.5:0.5b a8b0c5157701（家目录拷回，397MB）、qwen2.5:7b 845dbda0ea48（4.7GB，从头重拉，03:35:35–约 04:03 UTC，约 28 分钟：du 读数约 2.5 分钟 blobs 887M、约 4.5 分钟 1.3G、约 6.5 分钟 1.7G、约 8.5 分钟 2.0G、约 10.5 分钟 2.3G、约 12.5 分钟 2.6G、约 14.5 分钟 2.9G、约 16.5 分钟 3.2G、约 18.5 分钟 3.5G、约 20.5 分钟 3.8G、约 22.5 分钟 4.1G、约 24.5 分钟 4.4G、约 26.5 分钟 4.7G、约 28.5 分钟 4.8G 完成，收尾变慢）、nomic-embed-text 0a109f422b47（274MB，重拉，04:04:10–约 04:05:53 UTC，约 1.5 分钟），digest 与 S2-4 一致；`ollama list` 三模型齐全。注意：7b 的 partial 文件是稀疏文件，看 du 才是真实进度；别因进度条数字就误判卡死、也别中途杀掉重拉。
- 聊天服务：7b 拉完后才起（默认模型已是 7b；7b 未到之前起服务 /chat 会报 503），setsid 形式（第 23 次的教训）。起服务那次 exec 报 output_drain_timeout，是已知情况（第 25 次的教训：server.py 子进程还在跑，不是起失败），/health 当即 ok=true，不用杀它。本次第一次 /chat 一次通过（89.4 秒，未触发第 44 次的冷启动 120 秒超时），model_unavailable 的教训仍保留——若报该错，先看 `ollama ps` 确认 7b 是否在加载，在加载就等一会儿重试，不要反复重启服务或重拉模型。
- 验证：/health ok=true、router_mode=live、model_present=true（三模型在列）；/chat 实测“你好，请用一句话介绍你自己”→“你好，我叫Qwen，是来自阿里云的大规模语言模型，很高兴为你服务。”（model=ollama-local，tokens 35/21，耗时 89.4s，$0）；`ollama ps` 见 qwen2.5:7b 845dbda0ea48 在跑（5.1GB，100% CPU）。根盘剩 1.9G。

## 第八十一次换机重起补充（2026-11-28 约 15:15 CST 换机，约 16:27 CST 恢复完成）

- 编号依据：`git log` 核对，仓库里最新提交仍是第 79 次（5f67650，12:08 完成）；第 80 次恢复作废——机器换到第 80 台后没来得及做恢复就又换机了，无提交、无记录。本次换机时间按本机 boot（2026-11-28 07:14:55 UTC）计，即第 81 台机器。
- 本次无新坑。zstd 这次已装（/usr/bin/zstd 1.5.5），开机无 apt 锁进程，全程没走 apt、没用 `dpkg-deb -x` 取回；cogentco 仍在源里，没删——下次如需 apt 仍须按 README 重删（rm + tee 重建或 sed 行内替换，见第 27/52 次）。
- 与第 22/23/25/28/30/44/50/55/74/75/77/78/79 次相同：这次 tar 包解出来的 `/usr/local/lib/ollama` 权限又是 770（第 73/76 次是 755），起服务前 `chmod 755` 修掉，之后 ollama 用户跑 llama-server --version（0.9.0-dev）一次通过。教训不变：每次装完先看权限、先以 ollama 用户跑一次 llama-server --version 再往下走，别赌。
- 其余老步骤一次走通：本地包 sha256 已验 1df9d622…，`zstd -dc` 流式解压到 /usr/local（约 8 秒，解压写 `-C /usr/local`，第 53 次的坑没重现），Ollama 0.40.17；useradd 按官方形式一次建对（`useradd -r -s /bin/false -U -m -d /usr/share/ollama ollama`，带 `-m -d`，第 21/31 次的坑没重现），另加 video/render 组；systemd 服务 + 代理 drop-in（取自 /etc/environment），服务第一次起就 active；0.5b 家目录拷回并 `chown -R ollama:ollama`（绝对路径 `cp -a /home/hatch/.ollama/models/. 目标/` 拷内容，服务已预建空 models 目录、未触发第 72 次的 models/models 嵌套坑）。
- 磁盘时序（第二十次的教训）：开局根盘剩 7.0G，装完 Ollama、拷完 0.5b 后剩 5.1G（overlay 记账抖动，第 28 次已有记录，拉模型前以最近一次 df 为准）；这次在拉模型前先清了 cuda_v12/v13 + vulkan（约 2.4G，清之前核过 /dev/nvidia* 与 /proc/driver/nvidia 均不存在），清后剩 6.5G 再拉，7b 加载正常、/chat 正常，证明删库安全。拉取期间未重启 ollama 服务（第 15 次教训）。拉完 7b 后剩 2.2G，拉完 nomic 后剩 2.0G，全程未触发 ENOSPC。
- 模型：qwen2.5:0.5b a8b0c5157701（家目录拷回，397MB）、qwen2.5:7b 845dbda0ea48（4.7GB，从头重拉，约 07:58–08:24 UTC，约 26 分钟：约 2 分钟 10%、约 7 分钟 33%、约 13 分钟 55%、约 19 分钟 73%、约 25 分钟 93%、约 26 分钟完成，收尾变慢）、nomic-embed-text 0a109f422b47（274MB，重拉，约 1.7 分钟），digest 与 S2-4 一致；`ollama list` 三模型齐全。注意：7b 的 partial 文件是稀疏文件，看 du 才是真实进度；别因进度条数字就误判卡死、也别中途杀掉重拉。
- 聊天服务：7b 拉完后才起（默认模型已是 7b；7b 未到之前起服务 /chat 会报 503），setsid 形式（第 23 次的教训）。起服务那次 exec 报 output_drain_timeout，是已知情况（第 25 次的教训：server.py 子进程还在跑，不是起失败），/health 当即 ok=true，不用杀它。本次第一次 /chat 一次通过（48.2 秒，未触发第 44 次的冷启动 120 秒超时），model_unavailable 的教训仍保留——若报该错，先看 `ollama ps` 确认 7b 是否在加载，在加载就等一会儿重试，不要反复重启服务或重拉模型。
- 验证：/health ok=true、router_mode=live、model_present=true（三模型在列）；/chat 实测“你好，请用一句话介绍你自己”→“你好，我叫Qwen，是来自阿里云的大规模语言模型。”（model=ollama-local，tokens 35/17，耗时 48.2s，$0）；`ollama ps` 见 qwen2.5:7b 845dbda0ea48 在跑（5.1GB，100% CPU）。根盘剩 1.9G。

## 第八十二次换机重起补充（2026-11-29 约 06:28 CST 换机，约 07:10 CST 恢复完成）

- 编号依据：`git log` 核对，仓库里最新提交仍是第 81 次（113fd68，16:27 完成）；其后无编号缺口。本次换机时间按本机 boot（2026-11-28 22:28:39 UTC）计，即第 82 台机器。
- 本次新情况：zstd 这次又没了（第 81 次是已装）：开机有 os-intent 重放进程（apt-get update）在占 apt/dpkg 锁，不要杀它；按第 14/23/25 次的办法，`dpkg-deb -x /var/cache/apt/archives/zstd_1.5.5+dfsg2-2build1.1_amd64.deb /tmp/zstd-pkg && cp /tmp/zstd-pkg/usr/bin/zstd /usr/bin/zstd`，zstd 1.5.5 到手，全程没走 apt。cogentco 仍在源里，没删——下次如需 apt 仍须按 README 重删（rm + tee 重建或 sed 行内替换，见第 27/52 次）。
- 与第 22/23/25/28/30/44/50/55/74/75/77/78/79/81 次相同：这次 tar 包解出来的 `/usr/local/lib/ollama` 权限又是 770（第 73/76 次是 755），起服务前 `chmod 755` 修掉，之后 ollama 用户跑 llama-server --version（0.9.0-dev）一次通过。教训不变：每次装完先看权限、先以 ollama 用户跑一次 llama-server --version 再往下走，别赌。
- 其余老步骤一次走通：本地包 sha256 已验 1df9d622…，`zstd -dc` 流式解压到 /usr/local（约 18 秒，解压写 `-C /usr/local`，第 53 次的坑没重现），Ollama 0.40.17；useradd 按官方形式一次建对（`useradd -r -s /bin/false -U -m -d /usr/share/ollama ollama`，带 `-m -d`，第 21/31 次的坑没重现），另加 video/render 组；systemd 服务 + 代理 drop-in（取自 /etc/environment），服务第一次起就 active；0.5b 家目录拷回并 `chown -R ollama:ollama`（绝对路径 `cp -a /home/hatch/.ollama/models/. 目标/` 拷内容，服务已预建空 models 目录、未触发第 72 次的 models/models 嵌套坑）。
- 磁盘时序（第二十次的教训）：开局根盘剩 7.4G，装完 Ollama 后剩 5.8G，拷 0.5b 后剩 5.4G，7b（4.7G）+ nomic（0.27G）不够；这次在拉模型前先清了 cuda_v12/v13 + vulkan（约 2.4G，清之前核过 /dev/nvidia* 与 /proc/driver/nvidia 均不存在），清后剩 6.7G 再拉，7b 加载正常、/chat 正常，证明删库安全。拉取期间未重启 ollama 服务（第 15 次教训）。拉完 7b 后剩 2.4G，拉完 nomic 后剩 1.9G，全程未触发 ENOSPC。
- 模型：qwen2.5:0.5b a8b0c5157701（家目录拷回，397MB）、qwen2.5:7b 845dbda0ea48（4.7GB，从头重拉，22:38:48–23:06:10 UTC，约 27 分钟：约 5 分钟 7b 实占 0.9G、约 9 分钟 1.7G、约 13 分钟 2.4G、约 17 分钟 3.0G、约 21 分钟 3.6G、约 25.5 分钟 4.2G、约 27 分钟完成，收尾变慢）、nomic-embed-text 0a109f422b47（274MB，重拉，23:06:19–23:08:01 UTC，约 1.7 分钟），digest 与 S2-4 一致；`ollama list` 三模型齐全。注意：7b 的 partial 文件是稀疏文件，看 du 才是真实进度；别因进度条数字就误判卡死、也别中途杀掉重拉。
- 聊天服务：7b 拉完后才起（默认模型已是 7b；7b 未到之前起服务 /chat 会报 503），setsid 形式（第 23 次的教训）。起服务那次 exec 报 output_drain_timeout，是已知情况（第 25 次的教训：server.py 子进程还在跑，不是起失败），/health 当即 ok=true，不用杀它。本次第一次 /chat 一次通过（62.4 秒，未触发第 44 次的冷启动 120 秒超时），model_unavailable 的教训仍保留——若报该错，先看 `ollama ps` 确认 7b 是否在加载，在加载就等一会儿重试，不要反复重启服务或重拉模型。
- 验证：/health ok=true、router_mode=live、model_present=true（三模型在列）；/chat 实测“你好，请用一句话介绍你自己”→“你好，我叫Qwen，是来自阿里云的大规模语言模型。”（model=ollama-local，tokens 35/17，耗时 62.4s，$0）；`ollama ps` 见 qwen2.5:7b 845dbda0ea48 在跑（5.1GB，100% CPU）。根盘剩 1.9G。

## 第八十三次换机重起补充（2026-11-29 约 08:34 CST 换机，约 10:23 CST 恢复完成）

- 编号依据：`git log` 核对，仓库里最新提交仍是第 82 次（92db238，07:10 完成）；83–90 号机均未及恢复就换掉了，无记录。本次换机时间按本机 boot（2026-11-29 00:34 UTC）计，即第 91 台机器；本次是第 83 次恢复。
- 本次新情况：zstd 这次是已装（第 82 次是缺失）：开机无 apt/dpkg 锁进程，全程没走 apt；cogentco 仍在源里，没删——下次如需 apt 仍须按 README 重删。`/usr/local/lib/ollama` 这次权限直接就是 755（第 82 次是 770），llama-server 以 ollama 用户一次通过（0.9.0-dev）；但 770 的教训仍保留——装完先看权限、先以 ollama 用户跑一次 llama-server --version 再往下走，别赌。
- 其余老步骤一次走通：本地包 sha256 已验 1df9d622…，`zstd -dc` 流式解压到 /usr/local（约 18 秒，解压写 `-C /usr/local`，第 53 次的坑没重现），Ollama 0.40.17；useradd 按官方形式一次建对（`useradd -r -s /bin/false -U -m -d /usr/share/ollama ollama`，带 `-m -d`，第 21/31 次的坑没重现），另加 video/render 组；systemd 服务 + 代理 drop-in（取自 /etc/environment），服务第一次起就 active；0.5b 家目录拷回并 `chown -R ollama:ollama`（绝对路径 `cp -a /home/hatch/.ollama/models/. 目标/` 拷内容，服务已预建空 models 目录、未触发第 72 次的 models/models 嵌套坑）。
- 磁盘时序（第二十次的教训）：开局根盘剩 6.9G，装完 Ollama + 拷 0.5b 后剩 5.0G，7b（4.7G）+ nomic（0.27G）不够；这次在拉模型前先清了 cuda_v12/v13 + vulkan（约 2.4G，清之前核过 /dev/nvidia* 与 /proc/driver/nvidia 均不存在），清后剩 6.1G 再拉，7b 加载正常、/chat 正常，证明删库安全。拉取期间未重启 ollama 服务（第 15 次教训）。拉完 7b 后剩 2.8G，拉完 nomic 后剩 1.9G，全程未触发 ENOSPC。
- 模型：qwen2.5:0.5b a8b0c5157701（家目录拷回，397MB）、qwen2.5:7b 845dbda0ea48（4.7GB，从头重拉，约 01:52–02:18 UTC，约 26 分钟：约 21 分钟 86%（4.0GB）、收尾约 2.8 MB/s、约 26 分钟完成，收尾变慢）、nomic-embed-text 0a109f422b47（274MB，重拉，02:19:22–02:20:55 UTC，约 1.5 分钟），digest 与 S2-4 一致；`ollama list` 三模型齐全。注意：7b 的 partial 文件是稀疏文件，看 du 才是真实进度；别因进度条数字就误判卡死、也别中途杀掉重拉。
- 聊天服务：7b 拉完后才起（默认模型已是 7b；7b 未到之前起服务 /chat 会报 503），setsid 形式（第 23 次的教训）。起服务那次 exec 报 output_drain_timeout，是已知情况（第 25 次的教训：server.py 子进程还在跑，不是起失败），/health 当即 ok=true，不用杀它。本次第一次 /chat 一次通过（76.5 秒，未触发第 44 次的冷启动 120 秒超时），model_unavailable 的教训仍保留——若报该错，先看 `ollama ps` 确认 7b 是否在加载，在加载就等一会儿重试，不要反复重启服务或重拉模型。
- 验证：/health ok=true、router_mode=live、model_present=true（三模型在列）；/chat 实测“你好，请用一句话介绍你自己”→“你好，我叫Qwen，是来自阿里云的大规模语言模型，很高兴为你服务。”（model=ollama-local，tokens 35/21，耗时 76.5s，$0）；`ollama ps` 见 qwen2.5:7b 845dbda0ea48 在跑（5.1GB，100% CPU）。根盘剩 1.9G。

## 第八十四次换机重起补充（2026-11-29 约 10:27 CST 换机，约 12:18 CST 恢复完成）

- 编号依据：`git log` 核对，仓库里最新提交仍是第 83 次（a228e53，10:23 完成）；83–90 号机均未及恢复就换掉了，无记录。本次换机时间按本机 boot（2026-11-29 02:27:39 UTC）计，即第 92 台机器；本次是第 84 次恢复。注意：第 83 次恢复 10:23 刚完成，4 分钟后（10:27:39）机器就换了，恢复作废。
- 本次无新坑。zstd 这次已装（/usr/bin/zstd 1.5.5），开机无 apt 锁进程，全程没走 apt；cogentco 仍在源里，没删——下次如需 apt 仍须按 README 重删。`/usr/local/lib/ollama` 这次权限直接就是 755（第 82 次是 770），llama-server 以 ollama 用户一次通过（0.9.0-dev）；但 770 的教训仍保留——装完先看权限、先以 ollama 用户跑一次 llama-server --version 再往下走，别赌。
- 其余老步骤一次走通：本地包 sha256 已验 1df9d622…，`zstd -dc` 流式解压到 /usr/local（约 7 秒，解压写 `-C /usr/local`，第 53 次的坑没重现），Ollama 0.40.17；useradd 按官方形式一次建对（`useradd -r -s /bin/false -U -m -d /usr/share/ollama ollama`，带 `-m -d`，第 21/31 次的坑没重现），另加 video/render 组；systemd 服务 + 代理 drop-in（取自 /etc/environment），服务第一次起就 active；0.5b 家目录拷回并 `chown -R ollama:ollama`（绝对路径 `cp -a /home/hatch/.ollama/models/. 目标/` 拷内容，服务已预建空 models 目录、未触发第 72 次的 models/models 嵌套坑）。
- 磁盘时序（第二十次的教训）：开局根盘剩 6.9G，装完 Ollama 后剩 5.0G；这次在拉模型前先清了 cuda_v12/v13 + vulkan（约 2.4G，清之前核过 /dev/nvidia* 与 /proc/driver/nvidia 均不存在），清后剩 6.8G 再拷 0.5b、再拉，7b 加载正常、/chat 正常，证明删库安全。拉取期间未重启 ollama 服务（第 15 次教训）。拉取期间 df 读数：7b 实占 4.0G 时剩 2.5G；拉完 7b + nomic 后剩 1.9G，全程未触发 ENOSPC。
- 模型：qwen2.5:0.5b a8b0c5157701（家目录拷回，397MB）、qwen2.5:7b 845dbda0ea48（4.7GB，从头重拉，约 03:48–04:13 UTC，约 25 分钟：约 7 分钟 1.2G、约 13 分钟 2.3G、约 19 分钟 3.2G、约 25 分钟 4.0G、收尾变慢）、nomic-embed-text 0a109f422b47（274MB，重拉，约 04:13–04:16 UTC，约 2 分钟），digest 与 S2-4 一致；`ollama list` 三模型齐全。注意：7b 的 partial 文件是稀疏文件，看 du 才是真实进度；别因进度条数字就误判卡死、也别中途杀掉重拉。
- 聊天服务：7b 拉完后才起（默认模型已是 7b；7b 未到之前起服务 /chat 会报 503），setsid 形式（第 23 次的教训）。起服务那次 exec 报 output_drain_timeout，是已知情况（第 25 次的教训：server.py 子进程还在跑，不是起失败），/health 当即 ok=true，不用杀它。本次第一次 /chat 一次通过（43.1 秒，未触发第 44 次的冷启动 120 秒超时），model_unavailable 的教训仍保留——若报该错，先看 `ollama ps` 确认 7b 是否在加载，在加载就等一会儿重试，不要反复重启服务或重拉模型。
- 验证：/health ok=true、router_mode=live、model_present=true（三模型在列）；/chat 实测“你好，请用一句话介绍你自己”→“你好，我叫Qwen，是来自阿里云的大规模语言模型，很高兴为你服务。”（model=ollama-local，tokens 35/21，耗时 43.1s，$0）；`ollama ps` 见 qwen2.5:7b 845dbda0ea48 在跑（5.1GB，100% CPU）。根盘剩 1.9G。

## 第八十五次换机重起补充（2026-11-29 约 14:36 CST 换机，约 15:06 CST 恢复完成）

- 编号依据：`git log` 核对，仓库里最新提交仍是第 84 次（802a3db，12:18 完成）；本次换机时间按本机 boot（2026-11-29 06:36:04 UTC）计，即第 94 台机器；本次是第 85 次恢复。注意：第 93 台（约 13:54 CST 启动）的第 85 次恢复做到 7b 25%（约 1.2GB，2.6 MB/s）时约 14:36 机器又换，恢复作废、无记录；本次在第 94 台从头重装。
- 本次新情况：zstd 这次又没了（第 84 次是已装）：开机有 os-intent 重放进程（apt-get update）在占 apt/dpkg 锁，不要杀它；按第 14/23/25 次的办法，`dpkg-deb -x /var/cache/apt/archives/zstd_1.5.5+dfsg2-2build1.1_amd64.deb /tmp/zstd-pkg && cp /tmp/zstd-pkg/usr/bin/zstd /usr/bin/zstd`，zstd 1.5.5 到手，全程没走 apt。cogentco 仍在源里，没删——下次如需 apt 仍须按 README 重删。
- 与第 22/23/25/28/30/44/50/55/74/75/77/78/79/82 次相同：这次 tar 包解出来的 `/usr/local/lib/ollama` 权限又是 770（第 83/84 次是 755），起服务前 `chmod 755` 修掉，之后 ollama 用户跑 llama-server --version（0.9.0-dev）一次通过。教训不变：每次装完先看权限、先以 ollama 用户跑一次 llama-server --version 再往下走，别赌。
- 其余老步骤一次走通：本地包 sha256 已验 1df9d622…，`zstd -dc` 流式解压到 /usr/local，Ollama 0.40.17；useradd 按官方形式一次建对（`useradd -r -s /bin/false -U -m -d /usr/share/ollama ollama`，带 `-m -d`，第 21/31 次的坑没重现），另加 video/render 组；systemd 服务 + 代理 drop-in（取自 /etc/environment），服务第一次起就 active；0.5b 家目录拷回并 `chown -R ollama:ollama`（绝对路径 `cp -a /home/hatch/.ollama/models/. 目标/` 拷内容，服务已预建空 models 目录、未触发第 72 次的 models/models 嵌套坑）。
- 磁盘时序（第二十次的教训）：开局根盘剩 7.5G，装完 Ollama 后剩 5.9G；这次在拉模型前先清了 cuda_v12/v13 + vulkan（约 2.4G，清之前核过 /dev/nvidia* 与 /proc/driver/nvidia 均不存在），清后剩 7.1G 再拷 0.5b、再拉，7b 加载正常、/chat 正常，证明删库安全。拉取期间未重启 ollama 服务（第 15 次教训）。拉完 7b 后剩 2.2G，拉完 nomic 后剩 2.0G，全程未触发 ENOSPC。
- 模型：qwen2.5:0.5b a8b0c5157701（家目录拷回，397MB）、qwen2.5:7b 845dbda0ea48（4.7GB，从头重拉，约 06:37–07:04 UTC，约 27 分钟：约 8 分钟 38%（1.8GB，3.6 MB/s）、约 18 分钟 72%（3.3GB，2.6 MB/s）、收尾变慢）、nomic-embed-text 0a109f422b47（274MB，重拉，07:04:36–07:06:17 UTC，约 1.7 分钟），digest 与 S2-4 一致；`ollama list` 三模型齐全。注意：7b 的 partial 文件是稀疏文件，看 du 才是真实进度；别因进度条数字就误判卡死、也别中途杀掉重拉。
- 聊天服务：7b 拉完后才起（默认模型已是 7b；7b 未到之前起服务 /chat 会报 503），setsid 形式（第 23 次的教训）。起服务那次 exec 报 output_drain_timeout，是已知情况（第 25 次的教训：server.py 子进程还在跑，不是起失败），/health 当即 ok=true，不用杀它。本次第一次 /chat 一次通过（40.1 秒，未触发第 44 次的冷启动 120 秒超时），model_unavailable 的教训仍保留——若报该错，先看 `ollama ps` 确认 7b 是否在加载，在加载就等一会儿重试，不要反复重启服务或重拉模型。
- 验证：/health ok=true、router_mode=live、model_present=true（三模型在列）；/chat 实测“你好，请用一句话介绍你自己”→“你好，我叫Qwen，是来自阿里云的大规模语言模型，很高兴为你服务。”（model=ollama-local，tokens 35/21，耗时 40.1s，$0）；`ollama ps` 见 qwen2.5:7b 845dbda0ea48 在跑（5.1GB，100% CPU）。根盘剩 2.0G。

## 第八十六次换机重起补充（2026-11-29 约 20:39 CST 换机，约 21:20 CST 恢复完成）

- 编号依据：`git log` 核对，仓库里最新提交仍是第 85 次（26b7092，15:06 完成）；本次换机时间按本机 boot（2026-11-29 12:39:53 UTC）计，即第 97 台机器；本次是第 86 次恢复。注意：第 95、96 台均未及恢复就换掉了，无记录。
- 本次新情况：zstd 这次又没了（第 85 次是已装）：开机有 os-intent 重放进程（apt-get update，pid 816）在占 apt/dpkg 锁，不要杀它；按第 14/23/25 次的办法，`dpkg-deb -x /var/cache/apt/archives/zstd_1.5.5+dfsg2-2build1.1_amd64.deb /tmp/zstd-pkg && cp /tmp/zstd-pkg/usr/bin/zstd /usr/bin/zstd`，zstd 1.5.5 到手，全程没走 apt。cogentco 仍在源里，没删——下次如需 apt 仍须按 README 重删。
- 与第 22/23/25/28/30/44/50/55/74/75/77/78/79/82/85 次相同：这次 tar 包解出来的 `/usr/local/lib/ollama` 权限又是 770（第 83/84 次是 755），起服务前 `chmod 755` 修掉，之后 ollama 用户跑 llama-server --version（0.9.0-dev）一次通过。教训不变：每次装完先看权限、先以 ollama 用户跑一次 llama-server --version 再往下走，别赌。
- 其余老步骤一次走通：本地包 sha256 已验 1df9d622…，`zstd -dc` 流式解压到 /usr/local，Ollama 0.40.17；useradd 按官方形式一次建对（`useradd -r -s /bin/false -U -m -d /usr/share/ollama ollama`，带 `-m -d`，第 21/31 次的坑没重现），另加 video/render 组；systemd 服务 + 代理 drop-in（取自 /etc/environment），服务第一次起就 active；0.5b 家目录拷回并 `chown -R ollama:ollama`（绝对路径 `cp -a /home/hatch/.ollama/models/. 目标/` 拷内容，服务已预建空 models 目录、未触发第 72 次的 models/models 嵌套坑）。
- 磁盘时序（第二十次的教训）：开局根盘剩 7.4G，装完 Ollama 后剩 5.2G；这次在拉模型前先清了 cuda_v12/v13 + vulkan（约 2.4G，清之前核过 /dev/nvidia* 与 /proc/driver/nvidia 均不存在），清后剩 6.7G 再拷 0.5b、再拉，7b 加载正常、/chat 正常，证明删库安全。拉取期间未重启 ollama 服务（第 15 次教训）。拉完 7b 后剩 2.2G，拉完 nomic 后剩 2.0G，全程未触发 ENOSPC。
- 模型：qwen2.5:0.5b a8b0c5157701（家目录拷回，397MB）、qwen2.5:7b 845dbda0ea48（4.7GB，从头重拉，约 27.5 分钟：约 2 分钟 8%（391MB，3.3 MB/s）、约 8 分钟 23%（1.1GB，du 实占）、约 18 分钟 66%（3.1GB）、约 25 分钟 89%（4.2GB）、收尾变慢）、nomic-embed-text 0a109f422b47（274MB，重拉，约 91 秒），digest 与 S2-4 一致；`ollama list` 三模型齐全。注意：7b 的 partial 文件是稀疏文件，看 du 才是真实进度；别因进度条数字就误判卡死、也别中途杀掉重拉。
- 聊天服务：7b 拉完后才起（默认模型已是 7b；7b 未到之前起服务 /chat 会报 503），setsid 形式（第 23 次的教训）。起服务那次 exec 报 output_drain_timeout，是已知情况（第 25 次的教训：server.py 子进程还在跑，不是起失败），/health 当即 ok=true，不用杀它。本次第一次 /chat 一次通过（63.2 秒，未触发第 44 次的冷启动 120 秒超时），model_unavailable 的教训仍保留——若报该错，先看 `ollama ps` 确认 7b 是否在加载，在加载就等一会儿重试，不要反复重启服务或重拉模型。
- 验证：/health ok=true、router_mode=live、model_present=true（三模型在列）；/chat 实测“你好，请用一句话介绍你自己”→“你好，我叫Qwen，是来自阿里云的大规模语言模型，很高兴为你服务。”（model=ollama-local，tokens 35/21，耗时 63.2s，$0）；`ollama ps` 见 qwen2.5:7b 845dbda0ea48 在跑（5.1GB，100% CPU）。根盘剩 2.0G。

## 第八十七次换机重起补充（2026-11-29 约 22:38 CST 换机，约 23:25 CST 恢复完成）

- 编号依据：`git log` 核对，仓库里最新提交仍是第 86 次（c5416f7，21:20 完成）；本次换机时间按本机 boot（2026-11-29 14:38:27 UTC）计，即第 98 台机器；本次是第 87 次恢复。注意：第 86 次恢复 21:20 刚完成，约 22:38 机器就换了，恢复作废。
- 本次无新坑：zstd 这次已装（/usr/bin/zstd 1.5.5，第 86 次是缺失），开机无 apt 锁进程，全程没走 apt；cogentco 仍在源里，没删——下次如需 apt 仍须按 README 重删。
- 与第 22/23/25/28/30/44/50/55/74/75/77/78/79/82/85/86 次相同：这次 tar 包解出来的 `/usr/local/lib/ollama` 权限又是 770（第 83/84 次是 755），起服务前 `chmod 755` 修掉，之后 ollama 用户跑 llama-server --version（0.9.0-dev）一次通过。教训不变：每次装完先看权限、先以 ollama 用户跑一次 llama-server --version 再往下走，别赌。
- 其余老步骤一次走通：本地包 sha256 已验 1df9d622…，`zstd -dc` 流式解压到 /usr/local，Ollama 0.40.17；useradd 按官方形式一次建对（`useradd -r -s /bin/false -U -m -d /usr/share/ollama ollama`，带 `-m -d`，第 21/31 次的坑没重现），另加 video/render 组；systemd 服务 + 代理 drop-in（取自 /etc/environment），服务第一次起就 active；0.5b 家目录拷回并 `chown -R ollama:ollama`（绝对路径 `cp -a /home/hatch/.ollama/models/. 目标/` 拷内容，服务已预建空 models 目录、未触发第 72 次的 models/models 嵌套坑）。
- 磁盘时序（第二十次的教训）：开局根盘剩 7.0G，装完 Ollama 后剩 5.0G；这次在拉模型前先清了 cuda_v12/v13 + vulkan（约 2.4G，清之前核过 /dev/nvidia* 与 /proc/driver/nvidia 均不存在），清后剩 6.2G 再拷 0.5b、再拉，7b 加载正常、/chat 正常，证明删库安全。拉取期间未重启 ollama 服务（第 15 次教训）。拉完 7b 后剩 2.2G，拉完 nomic 后剩 2.0G，全程未触发 ENOSPC。
- 模型：qwen2.5:0.5b a8b0c5157701（家目录拷回，397MB）、qwen2.5:7b 845dbda0ea48（4.7GB，从头重拉，约 14:53:49–15:21 UTC，约 27 分钟：约 2 分钟 9%（410MB，3.5 MB/s）、约 6 分钟 27%（1.3GB，4.0 MB/s）、约 12 分钟 52%（2.4GB，2.6 MB/s）、约 20 分钟 77%（3.6GB，2.6 MB/s）、约 26 分钟 97%（4.5GB）、收尾变慢）、nomic-embed-text 0a109f422b47（274MB，重拉，15:21:39–15:23:22 UTC，约 103 秒），digest 与 S2-4 一致；`ollama list` 三模型齐全。注意：7b 的 partial 文件是稀疏文件，看 du 才是真实进度；别因进度条数字就误判卡死、也别中途杀掉重拉。
- 聊天服务：7b 拉完后才起（默认模型已是 7b；7b 未到之前起服务 /chat 会报 503），setsid 形式（第 23 次的教训）。起服务那次 exec 报 output_drain_timeout，是已知情况（第 25 次的教训：server.py 子进程还在跑，不是起失败），/health 当即 ok=true，不用杀它。本次第一次 /chat 一次通过（65.0 秒，未触发第 44 次的冷启动 120 秒超时），model_unavailable 的教训仍保留——若报该错，先看 `ollama ps` 确认 7b 是否在加载，在加载就等一会儿重试，不要反复重启服务或重拉模型。
- 验证：/health ok=true、router_mode=live、model_present=true（三模型在列）；/chat 实测“你好，请用一句话介绍你自己”→“你好，我叫Qwen，是来自阿里云的大规模语言模型，很高兴为你服务。”（model=ollama-local，tokens 35/21，耗时 65.0s，$0）；`ollama ps` 见 qwen2.5:7b 845dbda0ea48 在跑（5.1GB，100% CPU）。根盘剩 1.9G。

## 第八十八次换机重起补充（2026-11-30 约 01:00 CST 换机，约 01:56 CST 恢复完成）

- 编号依据：`git log` 核对，仓库里最新提交仍是第 87 次（86f64b9，23:25 完成）；本次换机时间按本机 boot（2026-11-30 01:00:10 CST，btime 1795971610，machine-id 9ee8b301dc2245639aeabb077efddaab）计，即第 100 台机器；本次是第 88 次恢复。注意：第 99 台未及恢复就换掉了，无记录。
- 本次无新坑：zstd 这次已装（/usr/bin/zstd 1.5.5），开机无 apt 锁进程，全程没走 apt；cogentco 仍在源里，没删——下次如需 apt 仍须按 README 重删。
- 与第 22/23/25/28/30/44/50/55/74/75/77/78/79/82/85/86/87 次相同：这次 tar 包解出来的 `/usr/local/lib/ollama` 权限又是 770，起服务前 `chmod 755` 修掉，之后 ollama 用户跑 llama-server --version（0.9.0-dev）一次通过。教训不变：每次装完先看权限、先以 ollama 用户跑一次 llama-server --version 再往下走，别赌。
- 其余老步骤一次走通：本地包 sha256 已验 1df9d622…，`zstd -dc` 流式解压到 /usr/local，Ollama 0.40.17；useradd 按官方形式一次建对（`useradd -r -s /bin/false -U -m -d /usr/share/ollama ollama`，带 `-m -d`，第 21/31 次的坑没重现），另加 video/render 组；systemd 服务 + 代理 drop-in（取自 /etc/environment），服务第一次起就 active；0.5b 家目录拷回并 `chown -R ollama:ollama`（绝对路径 `cp -a /home/hatch/.ollama/models/. 目标/` 拷内容，服务已预建空 models 目录、未触发第 72 次的 models/models 嵌套坑）。
- 磁盘时序（第二十次的教训）：开局根盘剩 6.9G，装完 Ollama + 拷回 0.5b 后剩 5.0G；这次在拉模型前先清了 cuda_v12/v13 + vulkan（约 2.4G，清之前核过 /dev/nvidia* 与 /proc/driver/nvidia 均不存在），清后剩 6.4G 再拉，7b 加载正常、/chat 正常，证明删库安全。拉取期间未重启 ollama 服务（第 15 次教训）。拉完 7b + nomic 后剩 1.9G，全程未触发 ENOSPC。
- 模型：qwen2.5:0.5b a8b0c5157701（家目录拷回，397MB）、qwen2.5:7b 845dbda0ea48（4.7GB，从头重拉，约 17:26:01–17:54:58 UTC，约 29 分钟：约 3 分钟 568MB（3.4 MB/s）、约 5 分钟 977MB、约 7 分钟 1.3G、约 11 分钟 1.9G、约 15 分钟 2.5G、约 20 分钟 3.1G、约 24 分钟 3.7G、约 28 分钟 4.3G、收尾变慢）、nomic-embed-text 0a109f422b47（274MB，7b 之前先拉，约 11.5 秒，35 MB/s），digest 与 S2-4 一致；`ollama list` 三模型齐全。注意：7b 的 partial 文件是稀疏文件，看 du 才是真实进度；别因进度条数字就误判卡死、也别中途杀掉重拉。
- 聊天服务：7b 拉完后才起（默认模型已是 7b；7b 未到之前起服务 /chat 会报 503），setsid 形式（第 23 次的教训）。起服务那次 exec 报 output_drain_timeout，是已知情况（第 25 次的教训：server.py 子进程还在跑，不是起失败），/health 当即 ok=true，不用杀它。本次第一次 /chat 一次通过（66.4 秒，未触发第 44 次的冷启动 120 秒超时），model_unavailable 的教训仍保留——若报该错，先看 `ollama ps` 确认 7b 是否在加载，在加载就等一会儿重试，不要反复重启服务或重拉模型。
- 验证：/health ok=true、router_mode=live、model_present=true（三模型在列）；/chat 实测“你好，请用一句话介绍你自己”→“你好，我叫Qwen，是来自阿里云的大规模语言模型。”（model=ollama-local，tokens 35/17，耗时 66.4s，$0）；`ollama ps` 见 qwen2.5:7b 845dbda0ea48 在跑（5.1GB，100% CPU）。根盘剩 1.9G。

## 第八十九次换机重起补充（2026-11-30 约 06:34 CST 换机，约 07:10 CST 恢复完成）

- 编号依据：`git log` 核对，仓库里最新提交仍是第 88 次（112f39a，约 01:56 完成）；本次换机时间按本机 boot（2026-11-30 06:34:27 CST，btime 1795991667，machine-id c4c67f44d1ae4be1b61788d51995da9b）计，即第 108 台机器；本次是第 89 次恢复。注意：第 101–106 台均未及恢复就换掉了，无记录（其中第 103/104/105/106 台由 03:41/04:41/05:11/05:41 轮快照核实过机号）；第 89 次恢复 06:19 派单时本机还是第 106 台，动手时已换成第 107 台（boot 05:56:57 CST，machine-id 38dcee9ff7b54d7cb6fb0d2d33b9066c），在第 107 台上 7b 拉到约 36%（1.7G，22:33 UTC）时约 06:34 又换机，拉取随旧机消失、本次尝试无完成记录；本次在第 108 台上从头重做。
- 本次新情况：zstd 这次又没了：开机有 os-intent 重放进程（apt-get install cpu-checker，pid 3032）在占 apt/dpkg 锁，不要杀它；按第 14/23/25 次的办法，`dpkg-deb -x /var/cache/apt/archives/zstd_1.5.5+dfsg2-2build1.1_amd64.deb /tmp/zstd-pkg && cp /tmp/zstd-pkg/usr/bin/zstd /usr/bin/zstd`，zstd 1.5.5 到手，全程没走 apt。cogentco 仍在源里，没删——下次如需 apt 仍须按 README 重删。
- 与第 22/23/25/28/30/44/50/55/74/75/77/78/79/82/85/86/87/88 次相同：这次 tar 包解出来的 `/usr/local/lib/ollama` 权限又是 770，起服务前 `chmod 755` 修掉，之后 ollama 用户跑 llama-server --version（0.9.0-dev）一次通过。教训不变：每次装完先看权限、先以 ollama 用户跑一次 llama-server --version 再往下走，别赌。
- 其余老步骤一次走通：本地包 sha256 已验 1df9d622…，`zstd -dc` 流式解压到 /usr/local，Ollama 0.40.17；useradd 按官方形式一次建对（`useradd -r -s /bin/false -U -m -d /usr/share/ollama ollama`，带 `-m -d`，第 21/31 次的坑没重现），另加 video/render 组；systemd 服务 + 代理 drop-in（取自 /etc/environment），服务第一次起就 active；0.5b 家目录拷回并 `chown -R ollama:ollama`（绝对路径 `cp -a /home/hatch/.ollama/models/. 目标/` 拷内容，服务已预建空 models 目录、未触发第 72 次的 models/models 嵌套坑）。
- 磁盘时序（第二十次的教训）：开局根盘剩 7.4G，装完 Ollama 后剩 5.6G；这次在拉模型前先清了 cuda_v12/v13 + vulkan（约 2.4G，清之前核过 /dev/nvidia* 与 /proc/driver/nvidia 均不存在），清后 df 读 6.9G 再拉，7b 加载正常、/chat 正常，证明删库安全。拉取期间未重启 ollama 服务（第 15 次教训）。拉完 7b + nomic 后剩 1.9G，全程未触发 ENOSPC。
- 模型：qwen2.5:0.5b a8b0c5157701（家目录拷回，397MB）、qwen2.5:7b 845dbda0ea48（4.7GB，从头重拉，约 22:38:00–23:08:48 UTC，约 31 分钟：约 2 分钟 355MB（2.9 MB/s）、约 8 分钟 1.2G、约 15 分钟 2.2G（48%，2.6 MB/s）、约 21 分钟 3.2G（69%，2.5 MB/s）、约 27 分钟 4.2G（90%，2.8 MB/s）、收尾变慢）、nomic-embed-text 0a109f422b47（274MB，7b 之前先拉，约 1 分钟），digest 与 S2-4 一致；`ollama list` 三模型齐全。注意：7b 的 partial 文件是稀疏文件，看 du 才是真实进度；别因进度条数字就误判卡死、也别中途杀掉重拉。
- 聊天服务：7b 拉完后才起（默认模型已是 7b；7b 未到之前起服务 /chat 会报 503），setsid 形式（第 23 次的教训）。起服务那次 exec 报 output_drain_timeout，是已知情况（第 25 次的教训：server.py 子进程还在跑，不是起失败），/health 当即 ok=true，不用杀它。本次第一次 /chat 一次通过（62.3 秒，未触发第 44 次的冷启动 120 秒超时），model_unavailable 的教训仍保留——若报该错，先看 `ollama ps` 确认 7b 是否在加载，在加载就等一会儿重试，不要反复重启服务或重拉模型。
- 验证：/health ok=true、router_mode=live、model_present=true（三模型在列）；/chat 实测“你好，请用一句话介绍你自己”→“你好，我叫Qwen，是来自阿里云的大规模语言模型。”（model=ollama-local，tokens 35/17，耗时 62.3s，$0）；`ollama ps` 见 qwen2.5:7b 845dbda0ea48 在跑（5.1GB，100% CPU）。根盘剩 1.9G。

## 第九十次换机重起补充（2026-11-30 约 07:31 CST 换机，约 08:41 CST 恢复完成）

- 编号依据：`git log` 核对，仓库里最新提交仍是第 89 次（a2edf47，约 07:10 完成）；本次换机时间按本机 boot（2026-11-30 07:31:01 CST，btime 1795995061，machine-id 62725524cadf41bb8331b3fa37050f35）计，即第 109 台机器；本次是第 90 次恢复。注意：第 89 次恢复 07:12 刚完成，约 07:31 机器就换了，恢复作废；本次派单时本机已是第 109 台，恢复全程未再换机。
- 本次无新坑：zstd 这次已装（/usr/bin/zstd 1.5.5），开机无 apt 锁进程，全程没走 apt；cogentco 仍在源里，没删——下次如需 apt 仍须按 README 重删。
- 与第 22/23/25/28/30/44/50/55/74/75/77/78/79/82/85/86/87/88/89 次相同：这次 tar 包解出来的 `/usr/local/lib/ollama` 权限又是 770，起服务前 `chmod 755` 修掉，之后 ollama 用户跑 llama-server --version（0.9.0-dev）一次通过。教训不变：每次装完先看权限、先以 ollama 用户跑一次 llama-server --version 再往下走，别赌。
- 其余老步骤一次走通：本地包 sha256 已验 1df9d622…，`zstd -dc` 流式解压到 /usr/local，Ollama 0.40.17；useradd 按官方形式一次建对（`useradd -r -s /bin/false -U -m -d /usr/share/ollama ollama`，带 `-m -d`，第 21/31 次的坑没重现），另加 video/render 组；systemd 服务 + 代理 drop-in（取自 /etc/environment），服务第一次起就 active；0.5b 家目录拷回并 `chown -R ollama:ollama`（绝对路径 `cp -a /home/hatch/.ollama/models/. 目标/` 拷内容，服务已预建空 models 目录、未触发第 72 次的 models/models 嵌套坑）。
- 磁盘时序（第二十次的教训）：开局根盘剩 6.9G，装完 Ollama 后剩 5.0G；这次在拉模型前先清了 cuda_v12/v13 + vulkan（约 2.4G，清之前核过 /dev/nvidia* 与 /proc/driver/nvidia 均不存在），清后剩 6.6G 再拉，7b 加载正常、/chat 正常，证明删库安全。拉取期间未重启 ollama 服务（第 15 次教训）。拉完 7b + nomic 后剩 1.9G，全程未触发 ENOSPC。
- 模型：qwen2.5:0.5b a8b0c5157701（家目录拷回，397MB）、qwen2.5:7b 845dbda0ea48（4.7GB，从头重拉，约 00:09:29–00:38:52 UTC，约 29 分钟：约 2 分钟 12%（541MB，4.3 MB/s）、收尾变慢）、nomic-embed-text 0a109f422b47（274MB，7b 之前先拉，约 12 秒，33 MB/s），digest 与 S2-4 一致；`ollama list` 三模型齐全。注意：7b 的 partial 文件是稀疏文件，看 du 才是真实进度；别因进度条数字就误判卡死、也别中途杀掉重拉。
- 聊天服务：7b 拉完后才起（默认模型已是 7b；7b 未到之前起服务 /chat 会报 503），setsid 形式（第 23 次的教训）。起服务那次 exec 报 output_drain_timeout，是已知情况（第 25 次的教训：server.py 子进程还在跑，不是起失败），/health 当即 ok=true，不用杀它。本次第一次 /chat 一次通过，但耗时 84.4 秒（服务端 latency，curl 全程 1 分 24.5 秒，含 7b 首次加载；第 44 次的冷启动 120 秒超时教训仍保留——本次 curl 超时设 180 秒才没断），model_unavailable 的教训仍保留——若报该错，先看 `ollama ps` 确认 7b 是否在加载，在加载就等一会儿重试，不要反复重启服务或重拉模型。
- 验证：/health ok=true、router_mode=live、model_present=true（三模型在列）；/chat 实测“你好，请用一句话介绍你自己”→“你好，我叫Qwen，是来自阿里云的大规模语言模型，很高兴为你服务。”（model=ollama-local，tokens 35/21，耗时 84.4s，$0）；`ollama ps` 见 qwen2.5:7b 845dbda0ea48 在跑（5.1GB，100% CPU）。根盘剩 1.9G。

## 第九十一次换机重起补充（2026-11-30 约 08:41 CST 换机，约 09:21 CST 恢复完成）

- 编号依据：`git log` 核对，仓库里最新提交仍是第 90 次（c2973d4，约 08:41 完成）；本次换机时间按本机 boot（2026-11-30 08:40:55 CST，btime 1795999255，machine-id d6af830c9dfc4556abeb669e13a0163b）计，即第 110 台机器；本次是第 91 次恢复。注意：第 90 次恢复 08:40 刚完成、验证完不到 1 分钟机器就换了，恢复作废，记录已推送未丢；本次 08:46 派单时本机已是第 110 台，恢复全程未再换机。
- 本次新情况：apt 缓存是空的（/var/cache/apt/archives 里 0 个 .deb），dpkg-deb 取回 zstd 的老办法走不通；zstd 这次又没了，开机无 apt 锁进程。处理：先删 cogentco（sed 就地改写一次成功，只留 azure，备份 ubuntu.sources.bak-cogentco），再 `apt-get update && apt-get install -y zstd`（update 23 秒），zstd 1.5.5 到手，全程只走 azure。教训：缓存为空时别在 dpkg-deb 上耗时间，直接走 apt（先删 cogentco）。
- 与第 19/20/21/27/31/32 次相同：这次 tar 包解出来的 `/usr/local/lib/ollama` 权限直接就是 755（第 22/23/25/28/30/44/50/55/74/75/77/78/79/82/85/86/87/88/89/90 次是 770），llama-server 以 ollama 用户一次跑通（version 0.9.0-dev）；但 770 的教训仍保留——装完先看权限、先以 ollama 用户跑一次 llama-server --version 再往下走，别赌。
- 其余老步骤一次走通：本地包 sha256 已验 1df9d622…，`zstd -dc` 流式解压到 /usr/local，Ollama 0.40.17；useradd 按官方形式一次建对（`useradd -r -s /bin/false -U -m -d /usr/share/ollama ollama`，带 `-m -d`，第 21/31 次的坑没重现），另加 video/render 组；systemd 服务 + 代理 drop-in（取自 /etc/environment），服务第一次起就 active；0.5b 家目录拷回并 `chown -R ollama:ollama`（绝对路径 `cp -a /home/hatch/.ollama/models/. 目标/` 拷内容，服务已预建空 models 目录、未触发第 72 次的 models/models 嵌套坑）。
- 磁盘时序（第二十次的教训）：开局根盘剩 7.5G，装完 Ollama 后剩 5.5G；这次在拉模型前先清了 cuda_v12/v13 + vulkan（约 2.4G，清之前核过 /dev/nvidia* 与 /proc/driver/nvidia 均不存在），清后剩 6.9G 再拉，7b 加载正常、/chat 正常，证明删库安全。拉取期间未重启 ollama 服务（第 15 次教训）。拉完 7b + nomic 后剩 2.1G，全程未触发 ENOSPC。
- 模型：qwen2.5:0.5b a8b0c5157701（家目录拷回，397MB）、qwen2.5:7b 845dbda0ea48（4.7GB，从头重拉，约 00:50:31–01:17:30 UTC，约 27 分钟：约 2 分钟 10%（447MB，3.6 MB/s）、约 7 分钟 31%（1.5GB，2.6 MB/s）、约 12 分钟 51%（2.4GB）、约 18 分钟 71%（3.3GB）、约 25 分钟 95%（4.4GB）、收尾变慢）、nomic-embed-text 0a109f422b47（274MB，7b 之前先拉，约 17 秒，19 MB/s），digest 与 S2-4 一致；`ollama list` 三模型齐全。注意：7b 的 partial 文件是稀疏文件，看 du 才是真实进度；别因进度条数字就误判卡死、也别中途杀掉重拉。
- 聊天服务：7b 拉完后才起（默认模型已是 7b；7b 未到之前起服务 /chat 会报 503），setsid 形式（第 23 次的教训）。起服务那次 exec 报 output_drain_timeout，是已知情况（第 25 次的教训：server.py 子进程还在跑，不是起失败），/health 当即 ok=true，不用杀它。本次第一次 /chat 一次通过，耗时 61.4 秒（服务端 latency，curl 全程 61.7 秒；第 90 次的教训——首次 /chat 超时设 180 秒，第 44 次的冷启动 120 秒超时教训仍保留），model_unavailable 的教训仍保留——若报该错，先看 `ollama ps` 确认 7b 是否在加载，在加载就等一会儿重试，不要反复重启服务或重拉模型。
- 验证：/health ok=true、router_mode=live、model_present=true（三模型在列）；/chat 实测“你好，请用一句话介绍你自己”→“你好，我叫Qwen，是来自阿里云的大规模语言模型。”（model=ollama-local，tokens 35/17，耗时 61.4s，$0）；`ollama ps` 见 qwen2.5:7b 845dbda0ea48 在跑（5.1GB，100% CPU）。根盘剩 2.1G。

## 第九十二次换机重起补充（2026-11-30 约 11:22 CST 换机，约 12:50 CST 恢复完成）

- 编号依据：`git log` 核对，仓库里最新提交仍是第 91 次（bcb3ab0，约 09:21 完成）；本次换机时间按本机 boot（2026-11-30 11:22:37 CST，btime 1796008957，machine-id 8d31354a03b54f13b04c5b419226874f）计，即第 111 台机器；本次是第 92 次恢复。注意：第 91 次恢复 09:23 刚完成，约 11:22 机器就换了，恢复作废，记录已推送未丢；本次派单时本机已是第 111 台，恢复全程未再换机。
- 本次无新坑：zstd 这次已装（/usr/bin/zstd），开机无 apt 锁进程，全程没走 apt；cogentco 仍在源里，没删——下次如需 apt 仍须按 README 重删（第 91 次的缓存为空教训仍保留：缓存 0 个 .deb 时 dpkg-deb 取回走不通，直接删 cogentco 走 apt）。
- 与第 22/23/25/28/30/44/50/55/74/75/77/78/79/82/85/86/87/88/89/90 次相同：这次 tar 包解出来的 `/usr/local/lib/ollama` 权限又是 770，起服务前 `chmod 755` 修掉，之后 ollama 用户跑 llama-server --version（0.9.0-dev）一次通过。教训不变：每次装完先看权限、先以 ollama 用户跑一次 llama-server --version 再往下走，别赌。
- 其余老步骤一次走通：本地包 sha256 已验 1df9d622…，`zstd -dc` 流式解压到 /usr/local，Ollama 0.40.17；useradd 按官方形式一次建对（`useradd -r -s /bin/false -U -m -d /usr/share/ollama ollama`，带 `-m -d`，第 21/31 次的坑没重现），另加 video/render 组；systemd 服务 + 代理 drop-in（取自 /etc/environment），服务第一次起就 active；0.5b 家目录拷回并 `chown -R ollama:ollama`（绝对路径 `cp -a /home/hatch/.ollama/models/. 目标/` 拷内容，服务已预建空 models 目录、未触发第 72 次的 models/models 嵌套坑）。
- 磁盘时序（第二十次的教训）：开局根盘剩 6.9G（新机 392M 已用）；这次 /usr/local 顶层无 cuda 目录，cuda_v12/v13 + vulkan 藏在 /usr/local/lib/ollama 里（1.3G + 1.1G + 39M，约 2.4G，清之前核过 /dev/nvidia* 与 /proc/driver/nvidia 均不存在），装完 Ollama 后先清，清后剩 6.9G 再拉，7b 加载正常、/chat 正常，证明删库安全。拉取期间未重启 ollama 服务（第 15 次教训）。拉完 7b + nomic 后剩 1.9G，全程未触发 ENOSPC。
- 模型：qwen2.5:0.5b a8b0c5157701（家目录拷回，397MB）、qwen2.5:7b 845dbda0ea48（4.7GB，从头重拉，约 04:16:36–04:44:10 UTC，约 27.5 分钟：中途 du 见 partial 2.6G（约 55%）、收尾变慢）、nomic-embed-text 0a109f422b47（274MB，7b 之前先拉，约 12 秒），digest 与 S2-4 一致；`ollama list` 三模型齐全。注意：7b 的 partial 文件是稀疏文件，看 du 才是真实进度；别因进度条数字就误判卡死、也别中途杀掉重拉。
- 聊天服务：7b 拉完后才起（默认模型已是 7b；7b 未到之前起服务 /chat 会报 503），setsid 形式（第 23 次的教训）。起服务那次 exec 报 output_drain_timeout，是已知情况（第 25 次的教训：server.py 子进程还在跑，不是起失败），/health 当即 ok=true，不用杀它。另：起服务后看 server.log 须进 jarvis-chat 目录看，家目录有个 2026-11-23 的旧 server.log，别看错。首次 /chat 先报了一次 model_unavailable（7b 还在首次加载，ollama ps 见 7b 100% CPU 在跑），等约 90 秒重试一次通过（第 44 次的冷启动教训仍保留；本次重试时服务端 latency 23.4 秒，curl 全程 23.4 秒——7b 已在内存里，不含首次加载；第 90 次的首次加载 84.4 秒仍是上限参考，curl 超时仍设 180 秒），model_unavailable 的教训仍保留——若报该错，先看 `ollama ps` 确认 7b 是否在加载，在加载就等一会儿重试，不要反复重启服务或重拉模型。
- 验证：/health ok=true、router_mode=live、model_present=true（三模型在列）；/chat 实测“你好，请用一句话介绍你自己”→“你好，我叫Qwen，是来自阿里云的大规模语言模型，很高兴为你服务。”（model=ollama-local，tokens 35/21，耗时 23.4s，$0）；`ollama ps` 见 qwen2.5:7b 845dbda0ea48 在跑（5.1GB，100% CPU）。根盘剩 1.9G。

## 第九十三次换机重起补充（2026-11-30 约 13:20 CST 换机，约 14:06 CST 恢复完成）

- 编号依据：`git log` 核对，仓库里最新提交仍是第 92 次（8167f05，约 12:51 完成）；本次换机时间按本机 boot（2026-11-30 13:19:54 CST，btime 1796015994，machine-id 499c0b22b9204426a488341ef12e3963）计，即第 112 台机器；本次是第 93 次恢复。注意：第 92 次恢复约 12:51 刚完成，约 13:20 机器就换了，恢复作废，记录已推送未丢；本次派单时本机已是第 112 台，恢复全程未再换机。
- 本次新情况：zstd 这次又没了，开机无 apt 锁进程；apt 缓存里有 zstd 包（zstd_1.5.5+dfsg2-2build1.1_amd64.deb），按第 14/23/25 次的办法，`dpkg-deb -x` 从本地缓存取回，zstd 1.5.5 到手，全程没走 apt。cogentco 仍在源里，没删——下次如需 apt 仍须按 README 重删（第 91 次的缓存为空教训仍保留：缓存 0 个 .deb 时 dpkg-deb 取回走不通，直接删 cogentco 走 apt）。
- 与第 19/20/21/27/31/32/45/46/47/48/49/51/53/54/91 次相同：这次 tar 包解出来的 `/usr/local/lib/ollama` 权限直接就是 755（第 22/23/25/28/30/44/50/55/74/75/77/78/79/82/85/86/87/88/89/90/92 次是 770），llama-server 以 ollama 用户一次跑通（version 0.9.0-dev）；但 770 的教训仍保留——装完先看权限、先以 ollama 用户跑一次 llama-server --version 再往下走，别赌。
- 其余老步骤一次走通：本地包 sha256 已验 1df9d622…，`zstd -dc` 流式解压到 /usr/local，Ollama 0.40.17；useradd 按官方形式一次建对（`useradd -r -s /bin/false -U -m -d /usr/share/ollama ollama`，带 `-m -d`，第 21/31 次的坑没重现），另加 video/render 组；systemd 服务 + 代理 drop-in（取自 /etc/environment），服务第一次起就 active；0.5b 家目录拷回并 `chown -R ollama:ollama`（绝对路径 `cp -a /home/hatch/.ollama/models/. 目标/` 拷内容，服务已预建空 models 目录、未触发第 72 次的 models/models 嵌套坑）。
- 磁盘时序（第二十次的教训）：开局根盘剩 7.4G；cuda_v12/v13 + vulkan 藏在 /usr/local/lib/ollama 里（约 2.4G，清之前核过 /dev/nvidia* 与 /proc/driver/nvidia 均不存在），装完 Ollama 后先清，清后剩 7.1G 再拉，7b 加载正常、/chat 正常，证明删库安全。拉取期间未重启 ollama 服务（第 15 次教训）。拉完 7b + nomic 后剩 1.9G，全程未触发 ENOSPC。
- 模型：qwen2.5:0.5b a8b0c5157701（家目录拷回，397MB）、qwen2.5:7b 845dbda0ea48（4.7GB，从头重拉，约 05:35:35–06:02:35 UTC，约 27 分钟：约 10 分钟 du 见 blobs 2.3G（约 40%）、约 20 分钟 3.8G（约 73%）、收尾变慢）、nomic-embed-text 0a109f422b47（274MB，7b 之后拉，约 2 分钟），digest 与 S2-4 一致；`ollama list` 三模型齐全。注意：7b 的 partial 文件是稀疏文件，看 du 才是真实进度；别因进度条数字就误判卡死、也别中途杀掉重拉。
- 聊天服务：7b 拉完后才起（默认模型已是 7b；7b 未到之前起服务 /chat 会报 503），setsid 形式（第 23 次的教训）。起服务那次 exec 报 output_drain_timeout，是已知情况（第 25 次的教训：server.py 子进程还在跑，不是起失败），/health 当即 ok=true，不用杀它。另：起服务后看 server.log 须进 jarvis-chat 目录看，家目录有个 2026-11-23 的旧 server.log，别看错。本次第一次 /chat 一次通过（服务端 latency 90.9 秒，curl 全程 91.1 秒，含 7b 首次加载；未触发第 44 次的冷启动 120 秒超时，curl 超时仍设 180 秒），model_unavailable 的教训仍保留——若报该错，先看 `ollama ps` 确认 7b 是否在加载，在加载就等一会儿重试，不要反复重启服务或重拉模型。
- 验证：/health ok=true、router_mode=live、model_present=true（三模型在列）；/chat 实测“你好，请用一句话介绍你自己”→“你好，我叫Qwen，是来自阿里云的大规模语言模型，很高兴为你服务。”（model=ollama-local，tokens 35/21，耗时 90.9s，$0）；`ollama ps` 见 qwen2.5:7b 845dbda0ea48 在跑（5.1GB，100% CPU）。根盘剩 1.9G。

## 第九十四次换机重起补充（2026-11-30 约 15:05 CST 换机，约 15:48 CST 恢复完成）

- 编号依据：`git log` 核对，仓库里最新提交仍是第 93 次（e3789e7，约 14:07 完成）；本次换机时间按本机 boot（2026-11-30 15:05:41 CST，btime 1796022341，machine-id 672507eeac9d4eed92e44bcc8ad6162e）计，即第 113 台机器；本次是第 94 次恢复。注意：第 93 次恢复约 14:07 刚完成，约 15:05 机器就换了，恢复作废，记录已推送未丢；本次派单时本机已是第 113 台，恢复全程未再换机。
- 本次无新坑：zstd 这次已装（/usr/bin/zstd 1.5.5），开机无 apt 锁进程，全程没走 apt；cogentco 仍在源里，没删——下次如需 apt 仍须按 README 重删（第 91 次的缓存为空教训仍保留：缓存 0 个 .deb 时 dpkg-deb 取回走不通，直接删 cogentco 走 apt）。
- 与第 19/20/21/27/31/32/45/46/47/48/49/51/53/54/91/93 次相同：这次 tar 包解出来的 `/usr/local/lib/ollama` 权限直接就是 755（第 22/23/25/28/30/44/50/55/74/75/77/78/79/82/85/86/87/88/89/90/92 次是 770），llama-server 以 ollama 用户一次跑通（version 0.9.0-dev）；但 770 的教训仍保留——装完先看权限、先以 ollama 用户跑一次 llama-server --version 再往下走，别赌。
- 本次新坑（models/models 嵌套又回来了，换了个写法）：0.5b 拷回时用了 `cp -r ~/.ollama/models /usr/share/ollama/.ollama/models`，服务已预建空 models 目录，cp 把整个 models 目录拷进了已存在的 models 目录，`ollama list` 为空、`/api/tags` 返回 `{"models":[]}`。修法：停 ollama 服务，删掉顶层被服务预建的空 blobs/manifests/manifests-v2，把 models/models/* 上移一层并删嵌套目录，`chown -R ollama:ollama`，重起服务后 `ollama list` 见到 qwen2.5:0.5b a8b0c5157701。教训：第 72/92/93 次用的 `cp -a /home/hatch/.ollama/models/. 目标/`（拷内容、带尾点）才是对的；`cp -r 源目录 目标目录` 在目标已存在时会嵌套一层，不要再用这种写法；拷完先 `ollama list` 核对，空表就是嵌套了。
- 其余老步骤一次走通：本地包 sha256 已验 1df9d622…，`zstd -dc` 流式解压到 /usr/local（约 21 秒），Ollama 0.40.17；useradd 按官方形式一次建对（`useradd -r -s /bin/false -U -m -d /usr/share/ollama ollama`，带 `-m -d`，第 21/31 次的坑没重现），另加 video/render 组；systemd 服务 + 代理 drop-in（取自 /etc/environment），服务第一次起就 active；0.5b 家目录拷回并 `chown -R ollama:ollama`（修完嵌套后）。
- 磁盘时序（第二十次的教训）：开局根盘剩 6.9G（新机 377M 已用）；cuda_v12/v13 + vulkan 藏在 /usr/local/lib/ollama 里（1.3G + 1.1G + 39M，约 2.4G，清之前核过 /dev/nvidia* 与 /proc/driver/nvidia 均不存在），装完 Ollama 后剩 5.0G，先清、清后剩 6.5G 再拉，7b 加载正常、/chat 正常，证明删库安全。拉取期间未重启 ollama 服务（第 15 次教训）。拉完 7b + nomic 后剩 1.9G，全程未触发 ENOSPC。
- 模型：qwen2.5:0.5b a8b0c5157701（家目录拷回，397MB）、qwen2.5:7b 845dbda0ea48（4.7GB，从头重拉，约 07:16–07:44 UTC，约 28 分钟：2% 起 3.7 MB/s，23% 1.1G，43% 2.0G，59% 2.7G，74% 3.5G，90% 4.2G，收尾变慢）、nomic-embed-text 0a109f422b47（274MB，7b 之后拉，约 94 秒），digest 与 S2-4 一致；`ollama list` 三模型齐全。注意：7b 的 partial 文件是稀疏文件，看 du 才是真实进度；别因进度条数字就误判卡死、也别中途杀掉重拉。
- 聊天服务：7b 拉完后才起（默认模型已是 7b；7b 未到之前起服务 /chat 会报 503），setsid 形式（第 23 次的教训）。起服务那次 exec 报 output_drain_timeout，是已知情况（第 25 次的教训：server.py 子进程还在跑，不是起失败），/health 当即 ok=true，不用杀它。另：起服务后看 server.log 须进 jarvis-chat 目录看，家目录有个 2026-11-23 的旧 server.log，别看错。本次第一次 /chat 一次通过（服务端 latency 82.8 秒，curl 全程 83.0 秒，含 7b 首次加载；curl 超时仍设 180 秒），model_unavailable 的教训仍保留——若报该错，先看 `ollama ps` 确认 7b 是否在加载，在加载就等一会儿重试，不要反复重启服务或重拉模型。
- 验证：/health ok=true、router_mode=live、model_present=true（三模型在列）；/chat 实测“你好，请用一句话介绍你自己”→“你好，我叫Qwen，是来自阿里云的大规模语言模型，很高兴为你服务。”（model=ollama-local，tokens 35/21，耗时 82.8s，$0）；`ollama ps` 见 qwen2.5:7b 845dbda0ea48 在跑（5.1GB，100% CPU）。根盘剩 1.9G。

## 第九十五次换机重起补充（2026-11-30 约 17:14 CST 换机，约 18:23 CST 恢复完成）

- 编号依据：`git log` 核对，仓库里最新提交仍是第 94 次（87606b3，约 15:48 完成）；本次换机时间按本机 boot（2026-11-30 17:14:36 CST，btime 1796030076，machine-id 4f124564de22478fb0b2cb0b2aee66fb）计，即第 114 台机器；本次是第 95 次恢复。注意：第 94 次恢复约 15:48 刚完成，约 17:14 机器就换了，恢复作废，记录已推送未丢；本次派单时本机已是第 114 台，恢复全程未再换机（btime 每次核对均为 1796030076）。
- 本次新坑（删 cogentco 别用 grep -v）：`ubuntu.sources` 的 URIs 行是 `http://azure.archive.ubuntu.com/ubuntu http://mirror.cogentco.com/pub/linux/ubuntu` 两个地址写在同一行，`grep -v cogentco` 会把整行 URIs 删掉，重建后的文件没有 URIs 行，apt 直接不可用（`grep URIs` 无结果才发现）。修法：整文件按原内容重写，URIs 行只写 azure 一项，再 `apt-get update` 验证（22 秒拉完，35.9MB）。教训：删 cogentco 要改 URIs 行本身（sed 掉 cogentco 那一段或整文件重写），不要用 grep -v 整行过滤；改完先 `grep URIs` 核对、再跑一次 apt update。
- 本次无其他新坑：zstd 这次已装（/usr/bin/zstd 1.5.5），开机无 apt 锁进程；cogentco 已删（只留 azure，备份 ubuntu.sources.bak-cogentco；本次源文件又是 nobody 拥有的 overlay metacopy，就地改写仍会报 Permission denied，须 rm + tee 重建，第 27 次的办法——但重建时踩了上面 grep -v 的坑）。
- 与第 19/20/21/27/31/32/45/46/47/48/49/51/53/54/91/93/94 次相同：这次 tar 包解出来的 `/usr/local/lib/ollama` 权限直接就是 755（第 22/23/25/28/30/44/50/55/74/75/77/78/79/82/85/86/87/88/89/90/92 次是 770），llama-server 以 ollama 用户一次跑通（version 0.9.0-dev）；但 770 的教训仍保留——装完先看权限、先以 ollama 用户跑一次 llama-server --version 再往下走，别赌。
- 其余老步骤一次走通：本地包 sha256 已验 1df9d622…，`zstd -dc` 流式解压到 /usr/local，Ollama 0.40.17；useradd 按官方形式一次建对（`useradd -r -s /bin/false -U -m -d /usr/share/ollama ollama`，带 `-m -d`，第 21/31 次的坑没重现），另加 video/render 组；systemd 服务 + 代理 drop-in（取自 /etc/environment），服务第一次起就 active；0.5b 家目录拷回并 `chown -R ollama:ollama`（绝对路径 `cp -r /home/hatch/.ollama/models/. 目标/` 拷内容，未触发第 94 次的 models/models 嵌套坑，`ollama list` 当即见到 0.5b）。
- 磁盘时序（第二十次的教训）：开局根盘剩 7.0G；cuda_v12/v13 + vulkan 藏在 /usr/local/lib/ollama 里（1.3G + 1.1G + 39M，约 2.4G，清之前核过 /dev/nvidia* 与 /proc/driver/nvidia 均不存在），装完 Ollama 后剩 5.7G，先清、清后剩 6.4G 再拉，7b 加载正常、/chat 正常，证明删库安全。拉取期间未重启 ollama 服务（第 15 次教训）。拉完 7b + nomic 后剩 1.9G，全程未触发 ENOSPC。
- 模型：qwen2.5:0.5b a8b0c5157701（家目录拷回，397MB）、qwen2.5:7b 845dbda0ea48（4.7GB，从头重拉，约 09:51–10:19 UTC，约 28 分钟：约 5 分钟 du 见 blobs 1.5G、约 9 分钟 2.3G、约 14 分钟 3.1G、约 19 分钟 3.8G、约 24 分钟 4.3G、收尾变慢）、nomic-embed-text 0a109f422b47（274MB，7b 之后拉，约 2 分钟），digest 与 S2-4 一致；`ollama list` 三模型齐全。注意：7b 的 partial 文件是稀疏文件，看 du 才是真实进度；别因进度条数字就误判卡死、也别中途杀掉重拉。
- 聊天服务：7b 拉完后才起（默认模型已是 7b；7b 未到之前起服务 /chat 会报 503），setsid 形式（第 23 次的教训）。起服务那次 exec 报 output_drain_timeout，是已知情况（第 25 次的教训：server.py 子进程还在跑，不是起失败），/health 当即 ok=true，不用杀它。另：起服务后看 server.log 须进 jarvis-chat 目录看，家目录有个 2026-11-23 的旧 server.log，别看错。本次第一次 /chat 一次通过（服务端 latency 42.6 秒，curl 全程 42.8 秒，含 7b 首次加载；curl 超时仍设 180 秒），未触发 model_unavailable；model_unavailable 的教训仍保留——若报该错，先看 `ollama ps` 确认 7b 是否在加载，在加载就等一会儿重试，不要反复重启服务或重拉模型。
- 验证：/health ok=true、router_mode=live、model_present=true（三模型在列）；/chat 实测“你好，请用一句话介绍你自己”→“你好，我叫Qwen，是来自阿里云的大规模语言模型，很高兴为你服务。”（model=ollama-local，tokens 35/21，耗时 42.6s，$0）；`ollama ps` 见 qwen2.5:7b 845dbda0ea48 在跑（5.1GB，100% CPU）。根盘剩 1.9G。

## 第九十六次换机重起补充（2026-11-30 约 19:22 CST 换机，约 20:13 CST 恢复完成）

- 编号依据：`git log` 核对，仓库里最新提交仍是第 95 次（862d765，约 18:23 完成）；本次换机时间按本机 boot（2026-11-30 19:22:46 CST，btime 1796037766，machine-id 50d61796c267411a98fe43d7f2ab7945）计，即第 115 台机器；本次是第 96 次恢复。注意：第 95 次恢复约 18:23 刚完成，约 19:22 机器就换了，恢复作废，记录已推送未丢；本次派单时本机已是第 115 台，恢复全程未再换机。
- 本次无新坑，老步骤一次走通：zstd 1.5.5 已装、开机无 apt 锁进程，全程没走 apt，cogentco 仍在源里（下次如需 apt 仍须按 README 重删）；本地包 sha256 已验 1df9d622…，`zstd -dc` 流式解压到 /usr/local，Ollama 0.40.17；useradd 按官方形式一次建对（`useradd -r -s /bin/false -U -m -d /usr/share/ollama ollama`，带 `-m -d`，第 21/31 次的坑没重现；本次没加 video/render 组，本机无 GPU、服务验证正常，不影响）；systemd 服务 + 代理 drop-in（取自 /etc/environment），服务第一次起就 active；0.5b 家目录拷回并 `chown -R ollama:ollama`（绝对路径 `cp -a /home/hatch/.ollama/models/. 目标/` 拷内容，未触发第 94 次的 models/models 嵌套坑，`ollama list` 当即见到 0.5b）。
- 与第 19/20/21/27/31/32 次相同：这次 tar 包解出来的 `/usr/local/lib/ollama` 权限直接就是 755（第 22/23/25/28/30 次是 770），llama-server 以 ollama 用户一次跑通（version 0.9.0-dev）；但 770 的教训仍保留——装完先看权限、先以 ollama 用户跑一次 llama-server --version 再往下走，别赌。
- 磁盘时序（第二十次的教训）：开局根盘剩 7.0G；cuda_v12/v13 + vulkan 藏在 /usr/local/lib/ollama 里（1.3G + 1.1G + 39M，约 2.4G，清之前核过 /dev/nvidia* 与 /proc/driver/nvidia 均不存在），装完 Ollama 后剩 5.1G，先清、清后剩 6.9G 再拉，7b 加载正常、/chat 正常，证明删库安全。拉取期间未重启 ollama 服务（第 15 次教训）。拉完 7b + nomic 后剩 1.9G，全程未触发 ENOSPC。
- 模型：qwen2.5:0.5b a8b0c5157701（家目录拷回，397MB）、qwen2.5:7b 845dbda0ea48（4.7GB，从头重拉，约 11:43–12:09 UTC，约 26 分钟：前段约 58 MB/s、约 4 分钟到 670MB 后降速至约 2.5 MB/s 走完余下约 4G；du 见 blobs：约 5 分钟 1.3G、约 9 分钟 1.9G、约 14 分钟 2.5G、约 19 分钟 3.1G、约 24 分钟 3.9G）、nomic-embed-text 0a109f422b47（274MB，7b 之后拉，约 96 秒），digest 与 S2-4 一致；`ollama list` 三模型齐全。注意：7b 的 partial 文件是稀疏文件，看 du 才是真实进度；别因进度条数字就误判卡死、也别中途杀掉重拉。
- 聊天服务：7b 拉完后才起（默认模型已是 7b；7b 未到之前起服务 /chat 会报 503），setsid 形式（第 23 次的教训）。起服务那次 exec 报 output_drain_timeout，是已知情况（第 25 次的教训：server.py 子进程还在跑，不是起失败），/health 当即 ok=true，不用杀它。另：起服务后看 server.log 须进 jarvis-chat 目录看，家目录有个 2026-11-23 的旧 server.log，别看错。本次第一次 /chat 一次通过（服务端 latency 72.0 秒，curl 全程 73 秒，含 7b 首次加载；curl 超时仍设 300 秒），未触发 model_unavailable；model_unavailable 的教训仍保留——若报该错，先看 `ollama ps` 确认 7b 是否在加载，在加载就等一会儿重试，不要反复重启服务或重拉模型。
- 验证：/health ok=true、router_mode=live、model_present=true（三模型在列）；/chat 实测“你好，请用一句话介绍你自己”→“你好，我叫Qwen，是来自阿里云的大规模语言模型。”（model=ollama-local，tokens 35/17，耗时 72.0s，$0）；`ollama ps` 见 qwen2.5:7b 845dbda0ea48 在跑（5.1GB，100% CPU）。根盘剩 1.9G。

## 第九十七次换机重起补充（2026-11-30 约 21:16 CST 换机，约 22:15 CST 恢复完成）

- 编号依据：`git log` 核对，仓库里最新提交仍是第 96 次（b091d49，约 20:13 完成）；本次换机时间按本机 boot（2026-11-30 21:16:20 CST，btime 1796044580，machine-id 8fe0b21d0f274d8582ada00e3384cf16）计，即第 116 台机器；本次是第 97 次恢复。注意：第 96 次恢复约 20:13 刚完成，约 21:16 机器就换了，恢复作废，记录已推送未丢；本次派单时本机已是第 116 台，恢复全程未再换机。
- 本次无新坑，老步骤一次走通：zstd 1.5.5 已装、开机无 apt 锁进程，全程没走 apt，cogentco 仍在源里（下次如需 apt 仍须按 README 重删）；本地包 sha256 已验 1df9d622…，`zstd -dc` 流式解压到 /usr/local，Ollama 0.40.17；useradd 按官方形式一次建对（`useradd -u 999 -U -m -d /usr/share/ollama -s /usr/sbin/nologin ollama`，带 `-m -d`，第 21/31 次的坑没重现；另加 video/render 组，uid 999 超出 UID_MIN 范围报了一行 warning，不影响）；systemd 服务 + 代理 drop-in（取自 /etc/environment），服务第一次起就 active；0.5b 家目录拷回并 `chown -R ollama:ollama`（绝对路径 `cp -a /home/hatch/.ollama/models/. 目标/` 拷内容，未触发第 94 次的 models/models 嵌套坑，`ollama list` 当即见到 0.5b）。
- 与第 19/20/21/27/31/32/45/46/47/48/49/51/53/54/91/93/94/95/96 次相同：这次 tar 包解出来的 `/usr/local/lib/ollama` 权限直接就是 755（第 22/23/25/28/30/44/50/55/74/75/77/78/79/82/85/86/87/88/89/90/92 次是 770），llama-server 以 ollama 用户一次跑通（version 0.9.0-dev）；但 770 的教训仍保留——装完先看权限、先以 ollama 用户跑一次 llama-server --version 再往下走，别赌。
- 磁盘时序（第二十次的教训）：开局根盘剩 7.0G；cuda_v12/v13 + vulkan 藏在 /usr/local/lib/ollama 里（约 2.4G，清之前核过 /dev/nvidia* 与 /proc/driver/nvidia 均不存在），装完 Ollama 后先清、清后剩 6.9G 再拉，7b 加载正常、/chat 正常，证明删库安全。拉取期间未重启 ollama 服务（第 15 次教训）。拉完 7b + nomic 后剩 2.0G，/chat 验证后剩 1.9G（overlay 记账抖动，见第 28 次），全程未触发 ENOSPC。
- 模型：qwen2.5:0.5b a8b0c5157701（家目录拷回，397MB）、qwen2.5:7b 845dbda0ea48（4.7GB，从头重拉，约 13:47–14:13 UTC，约 26 分钟：前段约 3.8–13 MB/s，收尾约 1.9 MB/s）、nomic-embed-text 0a109f422b47（274MB，7b 之后拉，约 1–2 分钟），digest 与 S2-4 一致；`ollama list` 三模型齐全。注意：7b 的 partial 文件是稀疏文件，看 du 才是真实进度；别因进度条数字就误判卡死、也别中途杀掉重拉。
- 聊天服务：7b 拉取期间先起（默认模型已是 7b；起服务时 7b 未到，/health 只列 0.5b，/chat 如预期报 model_unavailable 诚实 503，未出假回复），用脚本里的 `nohup python3 server.py > server.log 2>&1 &` 形式（第 23 次教训的 setsid 形式这次没用，服务照常活着、/health 当即 ok，exec 结束也没被清掉；但 setsid 仍是更稳的写法，下次仍优先 setsid）。另：起服务后看 server.log 须进 jarvis-chat 目录看，家目录有个 2026-11-23 的旧 server.log，别看错。本次第一次 /chat 一次通过（服务端 latency 44.2 秒，curl 全程 45 秒，含 7b 首次加载；curl 超时设 300 秒），未触发 model_unavailable；model_unavailable 的教训仍保留——若报该错，先看 `ollama ps` 确认 7b 是否在加载，在加载就等一会儿重试，不要反复重启服务或重拉模型。
- 验证：/health ok=true、router_mode=live、model_present=true（三模型在列）；/chat 实测“你好，请用一句话介绍你自己”→“你好，我叫Qwen，是来自阿里云的大规模语言模型，很高兴为你服务。”（model=ollama-local，tokens 35/21，耗时 44.2s，$0）；`ollama ps` 见 qwen2.5:7b 845dbda0ea48 在跑（5.1GB，100% CPU）。根盘剩 1.9G。

## 第九十八次换机重起补充（2026-11-30 约 23:26 CST 换机，2026-12-01 约 00:20 CST 恢复完成）

- 编号依据：`git log` 核对，仓库里最新提交仍是第 97 次（3ef8df5，约 22:17 完成）；本次换机时间按本机 boot（2026-11-30 23:26:03 CST，btime 1796052363，machine-id 6ab9e331b82848198f37621886184633）计，即第 117 台机器；本次是第 98 次恢复。注意：第 97 次恢复约 22:17 刚完成，约 23:26 机器就换了，恢复作废，记录已推送未丢；本次派单时本机已是第 117 台，恢复全程未再换机。
- 本次无新坑，老步骤一次走通：zstd 1.5.5 已装、开机无 apt 锁进程，全程没走 apt，cogentco 仍在源里（下次如需 apt 仍须按 README 重删）；本地包 sha256 已验 1df9d622…，`zstd -dc` 流式解压到 /usr/local，Ollama 0.40.17；useradd 按官方形式一次建对（`useradd -u 999 -U -m -d /usr/share/ollama -s /usr/sbin/nologin ollama`，带 `-m -d`，第 21/31 次的坑没重现；另加 video/render 组，uid 999 超出 UID_MIN 范围报了一行 warning，不影响）；systemd 服务 + 代理 drop-in（取自 /etc/environment），服务第一次起就 active；0.5b 家目录拷回并 `chown -R ollama:ollama`（绝对路径 `cp -a /home/hatch/.ollama/models/. 目标/` 拷内容，未触发第 94 次的 models/models 嵌套坑，`ollama list` 当即见到 0.5b）。
- 与第 19/20/21/27/31/32/45/46/47/48/49/51/53/54/91/93/94/95/96/97 次相同：这次 tar 包解出来的 `/usr/local/lib/ollama` 权限直接就是 755（第 22/23/25/28/30/44/50/55/74/75/77/78/79/82/85/86/87/88/89/90/92 次是 770），llama-server 以 ollama 用户一次跑通（version 0.9.0-dev）；但 770 的教训仍保留——装完先看权限、先以 ollama 用户跑一次 llama-server --version 再往下走，别赌。
- 磁盘时序（第二十次的教训）：开局根盘剩 7.0G；cuda_v12/v13 + vulkan 藏在 /usr/local/lib/ollama 里（约 2.4G），装完 Ollama 后先清、清后剩 6.9G 再拉，事后补核 /dev/nvidia* 与 /proc/driver/nvidia 均不存在、cuda/vulkan 目录已清，7b 加载正常、/chat 正常，证明删库安全。拉取期间未重启 ollama 服务（第 15 次教训）。拉完 7b + nomic 后剩 2.0G，/chat 验证后剩 1.9G（overlay 记账抖动，见第 28 次），全程未触发 ENOSPC。
- 模型：qwen2.5:0.5b a8b0c5157701（家目录拷回，397MB）、qwen2.5:7b 845dbda0ea48（4.7GB，从头重拉，约 26 分钟：前段短暂约 11 MB/s，随后稳定约 2.5 MB/s，收尾约 2.2 MB/s）、nomic-embed-text 0a109f422b47（274MB，7b 之后拉，约 1–2 分钟），digest 与 S2-4 一致；`ollama list` 三模型齐全。注意：7b 的 partial 文件是稀疏文件，看 du 才是真实进度；别因进度条数字就误判卡死、也别中途杀掉重拉。
- 聊天服务：7b 拉取期间先起（默认模型已是 7b；起服务时 7b 未到，/health 只列 0.5b，/chat 如预期报 model_unavailable 诚实 503，未出假回复），用脚本里的 `nohup python3 server.py > server.log 2>&1 &` 形式（第 23 次教训的 setsid 形式这次没用，服务照常活着、/health 当即 ok，exec 结束也没被清掉；但 setsid 仍是更稳的写法，下次仍优先 setsid）。另：起服务后看 server.log 须进 jarvis-chat 目录看，家目录有个 2026-11-23 的旧 server.log，别看错。本次第一次 /chat 一次通过（服务端 latency 80.1 秒，curl 全程 80.2 秒，含 7b 首次加载；curl 超时设 300 秒），未触发 model_unavailable；model_unavailable 的教训仍保留——若报该错，先看 `ollama ps` 确认 7b 是否在加载，在加载就等一会儿重试，不要反复重启服务或重拉模型。
- 验证：/health ok=true、router_mode=live、model_present=true（三模型在列）；/chat 实测“你好，请用一句话介绍你自己”→“你好，我叫Qwen，是来自阿里云的大规模语言模型。”（model=ollama-local，tokens 35/17，耗时 80.1s，$0）；`ollama ps` 见 qwen2.5:7b 845dbda0ea48 在跑（5.1GB，100% CPU）。根盘剩 1.9G。

## 第九十九次换机重起补充（2026-12-01 约 01:31 CST 换机，约 02:19 CST 恢复完成）

- 编号依据：`git log` 核对，仓库里最新提交仍是第 98 次（40ac683，约 00:20 完成）；本次换机时间按本机 boot（2026-12-01 01:31:40 CST，btime 1796059900，machine-id f0d5c6d9afec4e21a7c49d5b31efd710）计，即第 118 台机器；本次是第 99 次恢复。注意：第 98 次恢复约 00:20 刚完成，约 01:31 机器就换了，恢复作废，记录已推送未丢；本次派单时本机已是第 118 台，恢复全程未再换机。
- 本次跑 `~/recover-ollama-v18.sh` 一次走通，约 29 分钟（01:47–02:17 CST）：与第 98 次不同，zstd 本次缺失，脚本按老路删 cogentco、只留 azure 源走 apt 一次装上 zstd 1.5.5（无 apt 锁进程）；本地包 sha256 已验 1df9d622…，`zstd -dc` 流式解压到 /usr/local，Ollama 0.40.17；useradd 按官方形式一次建对（`useradd -u 999 -U -m -d /usr/share/ollama -s /usr/sbin/nologin ollama`，带 `-m -d`；另加 video/render 组，uid 999 超出 UID_MIN 范围报了一行 warning，不影响）；systemd 服务 + 代理 drop-in，服务第一次起就 active；0.5b 家目录拷回并 `chown -R ollama:ollama`（绝对路径 `cp -a /home/hatch/.ollama/models/. 目标/` 拷内容，未触发第 94 次的 models/models 嵌套坑，`ollama list` 当即见到 0.5b）。
- 与第 19/20/21/27/31/32/45/46/47/48/49/51/53/54/91/93/94/95/96/97/98 次相同：这次 tar 包解出来的 `/usr/local/lib/ollama` 权限直接就是 755（第 22/23/25/28/30/44/50/55/74/75/77/78/79/82/85/86/87/88/89/90/92 次是 770），llama-server 以 ollama 用户一次跑通（version 0.9.0-dev，build 1，commit 17701e48d）；但 770 的教训仍保留——装完先看权限、先以 ollama 用户跑一次 llama-server --version 再往下走，别赌。
- 磁盘时序（第二十次的教训）：开局根盘剩 7.5G；cuda_v12/v13 + vulkan 藏在 /usr/local/lib/ollama 里（约 2.4G），装完 Ollama 后先清、清后剩 7.3G 再拉，事后补核 /dev/nvidia* 不存在、cuda/vulkan 目录已清，7b 加载正常、/chat 正常，证明删库安全。拉取期间未重启 ollama 服务（第 15 次教训）。拉完 7b + nomic 后剩 2.2G，/chat 验证后剩 2.1G，全程未触发 ENOSPC。
- 模型：qwen2.5:0.5b a8b0c5157701（家目录拷回，397MB）、qwen2.5:7b 845dbda0ea48（4.7GB，从头重拉，约 25 分钟：全程稳定约 2.6–3.0 MB/s）、nomic-embed-text 0a109f422b47（274MB，7b 之后拉，约 2 分钟），digest 与 S2-4 一致；`ollama list` 三模型齐全。注意：7b 的 partial 文件是稀疏文件，看 du 才是真实进度；别因进度条数字就误判卡死、也别中途杀掉重拉。
- 聊天服务：7b 拉取期间先起（默认模型已是 7b；起服务时 7b 未到，/health 只列 0.5b，/chat 如预期报 model_unavailable 诚实 503，未出假回复），用脚本里的 `nohup python3 server.py > server.log 2>&1 &` 形式（第 23 次教训的 setsid 形式这次没用，服务照常活着、/health 当即 ok，exec 结束也没被清掉；但 setsid 仍是更稳的写法，下次仍优先 setsid）。另：起服务后看 server.log 须进 jarvis-chat 目录看，家目录有个 2026-11-23 的旧 server.log，别看错。本次第一次 /chat 一次通过（服务端 latency 68.5 秒，curl 全程 69 秒，含 7b 首次加载；curl 超时设 240 秒），未触发 model_unavailable；model_unavailable 的教训仍保留——若报该错，先看 `ollama ps` 确认 7b 是否在加载，在加载就等一会儿重试，不要反复重启服务或重拉模型。
- 验证：/health ok=true、router_mode=live、model_present=true（三模型在列）；/chat 实测“你好，请用一句话介绍自己”→“你好，我叫Qwen，是来自阿里云的大规模语言模型。”（model=ollama-local，tokens 35/17，耗时 68.5s，$0）；`ollama ps` 见 qwen2.5:7b 845dbda0ea48 在跑（5.1GB，100% CPU）。根盘剩 2.1G。

## 第一百次换机重起补充（2026-12-01 约 03:41 CST 换机，约 04:21 CST 恢复完成）

- 编号依据：`git log` 核对，仓库里最新提交仍是第 99 次（c220810，约 02:19 完成）；本次换机时间按本机 boot（2026-12-01 03:41:45 CST，btime 1796067705，machine-id 52ec37a1ca3a44bca67481de69a61cbe）计，即第 119 台机器；本次是第 100 次恢复。注意：第 99 次恢复约 02:19 刚完成，约 03:41 机器就换了，恢复作废，记录已推送未丢；本次派单时本机已是第 119 台，恢复全程未再换机（收尾核对 btime/machine-id 未变）。
- 本次手动按 `~/recover-ollama-v18.sh` 的步骤走（未直接跑脚本：脚本第 1 步走 apt，而开机时 os-intent 重放进程正占着 apt/dpkg 锁，pid 4439 在装 libpmem1；不要杀它）。zstd 本次缺失，按第 14/23 次的办法 `dpkg-deb -x` 从本地缓存取回 zstd 1.5.5，全程没走 apt；cogentco 仍在源里（下次如需 apt 仍须按 README 重删）。本地包 sha256 已验 1df9d622…，`zstd -dc` 流式解压到 /usr/local，Ollama 0.40.17；useradd 按官方形式一次建对（`useradd -r -s /bin/false -U -m -d /usr/share/ollama ollama`，带 `-m -d`，第 21 次的坑没重现；另加 video/render 组，uid 999）；systemd 服务 + 代理 drop-in（取自 /etc/environment），服务第一次起就 active；0.5b 家目录拷回并 `chown -R ollama:ollama`（绝对路径 `cp -a /home/hatch/.ollama/models/. 目标/` 拷内容，未触发第 94 次的 models/models 嵌套坑，`ollama list` 当即见到 0.5b）。
- 与第 19/20/21/27/31/32/45/46/47/48/49/51/53/54/91/93/94/95/96/97/98/99 次相同：这次 tar 包解出来的 `/usr/local/lib/ollama` 权限直接就是 755（第 22/23/25/28/30/44/50/55/74/75/77/78/79/82/85/86/87/88/89/90/92 次是 770），llama-server 以 ollama 用户一次跑通（version 0.9.0-dev，build 1，commit 17701e48d）；但 770 的教训仍保留——装完先看权限、先以 ollama 用户跑一次 llama-server --version 再往下走，别赌。
- 磁盘时序（第二十次的教训）：开局根盘剩 7.5G（可用 7.1G）；cuda_v12/v13 + vulkan 藏在 /usr/local/lib/ollama 里（约 2.4G，清之前核过 /dev/nvidia* 与 /proc/driver/nvidia 均不存在），装完 Ollama 后先清、清后剩 6.9G 再拉，7b 加载正常、/chat 正常，证明删库安全。拉取期间未重启 ollama 服务（第 15 次教训）。拉完 7b + nomic 后剩 2.0G，/chat 验证后剩 1.9G，全程未触发 ENOSPC。
- 模型：qwen2.5:0.5b a8b0c5157701（家目录拷回，397MB）、qwen2.5:7b 845dbda0ea48（4.7GB，从头重拉，约 27.5 分钟：19:51–20:19 UTC，平均约 2.9 MB/s）、nomic-embed-text 0a109f422b47（274MB，7b 之后拉，约 1–2 分钟），digest 与 S2-4 一致；`ollama list` 三模型齐全。注意：7b 的 partial 文件是稀疏文件，看 du 才是真实进度；别因进度条数字就误判卡死、也别中途杀掉重拉。
- 聊天服务：7b 拉取期间先起（默认模型已是 7b；起服务时 7b 未到，/health 只列 0.5b，拉取期间未调 /chat，未实测 model_unavailable 报错），用第 23 次教训的 setsid 形式 `cd 目录 && setsid nohup python3 server.py > server.log 2>&1 < /dev/null & disown`。另：起服务那次 exec 回显里出现过一行 `python3: can't open file '/home/hatch/server.py'`，随后核实服务进程（pid 5887）cwd 就是 jarvis-chat 目录、server.log 有 listening 行、/health 当即 ok——该报错行原因未查明、服务本身无碍，记下来供下次留意。起服务后看 server.log 须进 jarvis-chat 目录看，家目录有个 2026-11-23 的旧 server.log，别看错。本次第一次 /chat 一次通过（服务端 latency 40.4 秒，curl 全程约 41 秒，含 7b 首次加载；curl 超时设 300 秒），未触发 model_unavailable；model_unavailable 的教训仍保留——若报该错，先看 `ollama ps` 确认 7b 是否在加载，在加载就等一会儿重试，不要反复重启服务或重拉模型。
- 验证：/health ok=true、router_mode=live、model_present=true（三模型在列）；/chat 实测“你好，请用一句话介绍你自己”→“你好，我叫Qwen，是来自阿里云的大规模语言模型，很高兴为你服务。”（model=ollama-local，tokens 35/21，耗时 40.4s，$0）；`ollama ps` 见 qwen2.5:7b 845dbda0ea48 在跑（5.1GB，100% CPU）。根盘剩 1.9G。

## 第一百零一次换机重起补充（2026-12-01 约 05:17 CST 换机，约 06:15 CST 恢复完成）

- 编号依据：`git log` 核对，仓库里最新提交仍是第 100 次（8f28f6f，约 04:24 完成）；本次换机时间按本机 boot（2026-12-01 05:17 CST，uptime -s 2026-11-30 21:17:00 UTC，machine-id 8be2a4140a7041c6a155761e742bce4a）计，即第 120 台机器；本次是第 101 次恢复。注意：第 100 次恢复约 04:24 刚完成，约 05:17 机器就换了，恢复作废，记录已推送未丢；本次派单时本机已是第 120 台，恢复全程未再换机（收尾核对 machine-id 未变）。
- 本次直接跑了 `~/recover-ollama-v18.sh`（exit 0，全程约 28 分钟：21:44:45–22:13:09 UTC），与第 100 次手动走步骤不同。zstd 本次已装（/usr/bin/zstd），全程没走 apt；cogentco 仍在源里（没走 apt所以没删，下次如需 apt 仍须按 README 重删）。派单时核实：本机 ollama 未装、/health 不通、git HEAD 8f28f6f；工作区另有恢复前就存在的改动（.gitignore 已改、jarvis-p6-advtest 与 10_总管知识同步两个未跟踪目录），不是本轮改的，本轮只改 README。
- 其余老步骤一次走通：本地包 sha256 已验 1df9d622…，`zstd -dc` 流式解压到 /usr/local，Ollama 0.40.17；useradd 按脚本形式一次建对（uid 999，video/render 组；useradd 报 "uid 999 outside of the UID_MIN 1000 and UID_MAX 60000 range" 只是警告，无碍）；systemd 服务 + 代理 drop-in（取自 /etc/environment），服务第一次起就 active（`ollama up after 2 tries`）；0.5b 家目录拷回并 `chown -R ollama:ollama`（脚本 `cp -a /home/hatch/.ollama/models/. 目标/` 拷内容，未触发第 94 次的 models/models 嵌套坑，`ollama list` 当即见到 0.5b）。
- 这次 tar 包解出来的 `/usr/local/lib/ollama` 权限未及在 chmod 前核（脚本直接 `chmod 755`），修后 stat 为 755，llama-server 以 ollama 用户一次跑通（version 0.9.0-dev，build 1，commit 17701e48d）；770 的教训仍保留——装完先看权限、先以 ollama 用户跑一次 llama-server --version 再往下走，别赌。
- 磁盘时序（第二十次的教训）：开局根盘剩 7.5G（可用 7.0G）；cuda_v12/v13 + vulkan 藏在 /usr/local/lib/ollama 里（约 2.4G，脚本第 4 步已清，清之前核过 /dev/nvidia* 与 /proc/driver/nvidia 均不存在），装完 Ollama、0.5b 已拷、7b 拉到 18% 时剩 5.8G；拉取期间未重启 ollama 服务（第 15 次教训）。拉完 7b + nomic 后剩 2.0G，/chat 验证后剩 1.9G，全程未触发 ENOSPC。
- 模型：qwen2.5:0.5b a8b0c5157701（家目录拷回，397MB）、qwen2.5:7b 845dbda0ea48（4.7GB，从头重拉，约 24 分钟：21:47–22:11 UTC，约 2.6–2.9 MB/s）、nomic-embed-text 0a109f422b47（274MB，7b 之后拉，约 2 分钟），digest 与 S2-4 一致；`ollama list` 三模型齐全。注意：7b 的 partial 文件是稀疏文件，看 du 才是真实进度；别因进度条数字就误判卡死、也别中途杀掉重拉。
- 聊天服务：脚本第 7 步在 7b 拉取前就起了服务（默认模型已是 7b；起服务时 7b 未到，脚本自带的 /chat 测试如期报 model_unavailable——诚实门 503，不出假回复，这是步骤顺序所致、不是故障）。三模型齐后我单独实测：第一次 /chat 一次通过（服务端 latency 77.0 秒，curl 全程 77.3 秒，含 7b 首次加载；curl 超时设 240 秒），未触发 model_unavailable；model_unavailable 的教训仍保留——若报该错，先看 `ollama ps` 确认 7b 是否在加载，在加载就等一会儿重试，不要反复重启服务或重拉模型。
- 验证：/health ok=true、router_mode=live、model_present=true（三模型在列）；/chat 实测“你好，请用一句话介绍你自己”→“你好，我叫Qwen，是来自阿里云的大规模语言模型，很高兴为你服务。”（model=ollama-local，tokens 35/21，耗时 77.0s，$0）；`ollama ps` 见 qwen2.5:7b 845dbda0ea48 在跑（5.1GB，100% CPU）。根盘剩 1.9G。
- 本轮小教训：`~/recover-ollama-v18.log` 是 tee -a 追加写，里面混着之前多轮的旧行；查本轮须按 `recovery start 2026-11-30T21:44:45Z` 锚点切段，别把旧轮次的 nomic 拉取行、/health 行当成本轮的（本轮中途就差点误认）。以实时 `ollama list` 与 `curl /health` 为准，日志只作辅助。

## 第一百零二次换机重起补充（2026-12-01 约 07:25 CST 换机，约 08:16 CST 恢复完成）

- 编号依据：`git log` 核对，仓库里最新提交仍是第 101 次（b2750f6，约 06:15 完成）；本次换机时间按本机 boot（2026-12-01 07:25:53 CST，uptime -s 2026-11-30 23:25:53 UTC，machine-id c11c8fe813024c118fdd64d5f5c64025）计，即第 121 台机器；本次是第 102 次恢复。注意：第 101 次恢复约 06:15 刚完成，约 07:25 机器就换了，恢复作废，记录已推送未丢；本次派单时本机已是第 121 台，恢复全程未再换机（收尾核对 machine-id 未变）。
- 本次直接跑了 `~/recover-ollama-v18.sh`（exit 0，全程约 29 分钟：23:45:29–00:14:25 UTC）。zstd 本次已装（/usr/bin/zstd），全程没走 apt；cogentco 仍在源里（没走 apt所以没删，下次如需 apt 仍须按 README 重删）。派单时核实：本机 ollama 未装、/health 不通、git HEAD b2750f6、根盘可用 7.0G；工作区另有恢复前就存在的改动（.gitignore 已改、jarvis-p6-advtest 与 10_总管知识同步两个未跟踪目录），不是本轮改的，本轮只改 README。
- 其余老步骤一次走通：本地包 sha256 已验 1df9d622…，`zstd -dc` 流式解压到 /usr/local，Ollama 0.40.17；useradd 按脚本形式一次建对（uid 999，video/render 组；useradd 报 "uid 999 outside of the UID_MIN 1000 and UID_MAX 60000 range" 只是警告，无碍）；systemd 服务 + 代理 drop-in（取自 /etc/environment），服务第一次起就 active（`ollama up after 2 tries`）；0.5b 家目录拷回并 `chown -R ollama:ollama`（脚本 `cp -a /home/hatch/.ollama/models/. 目标/` 拷内容，未触发第 94 次的 models/models 嵌套坑，`ollama list` 当即见到 0.5b）。
- 这次 tar 包解出来的 `/usr/local/lib/ollama` 权限未及在 chmod 前核（脚本直接 `chmod 755`），修后 stat 为 755，llama-server 以 ollama 用户一次跑通（version 0.9.0-dev，build 1，commit 17701e48d）；770 的教训仍保留——装完先看权限、先以 ollama 用户跑一次 llama-server --version 再往下走，别赌。
- 磁盘时序（第二十次的教训）：开局根盘剩 7.5G（可用 7.0G）；cuda_v12/v13 + vulkan 藏在 /usr/local/lib/ollama 里（约 2.4G，脚本第 4 步已清，清之前核过 /dev/nvidia* 与 /proc/driver/nvidia 均不存在），装完 Ollama、0.5b 已拷后剩 6.9G 再拉，7b 加载正常、/chat 正常，证明删库安全。拉取期间未重启 ollama 服务（第 15 次教训）。拉完 7b + nomic 后剩 2.0G，/chat 验证后剩 1.9G，全程未触发 ENOSPC。
- 模型：qwen2.5:0.5b a8b0c5157701（家目录拷回，397MB）、qwen2.5:7b 845dbda0ea48（4.7GB，从头重拉，约 26 分钟：23:46–00:12 UTC，前段约 3.2–4.0 MB/s，中后段约 2.5–2.9 MB/s）、nomic-embed-text 0a109f422b47（274MB，7b 之后拉，约 2 分钟），digest 与 S2-4 一致；`ollama list` 三模型齐全。注意：7b 的 partial 文件是稀疏文件，看 du 才是真实进度；别因进度条数字就误判卡死、也别中途杀掉重拉。
- 聊天服务：脚本第 7 步在 7b 拉取前就起了服务（默认模型已是 7b；起服务时 7b 未到，脚本自带的 /chat 测试如期报 model_unavailable——诚实门 503，不出假回复，这是步骤顺序所致、不是故障）。三模型齐后我单独实测：第一次 /chat 一次通过（服务端 latency 86.1 秒，curl 全程 86.3 秒，含 7b 首次加载；curl 超时设 240 秒），未触发 model_unavailable；model_unavailable 的教训仍保留——若报该错，先看 `ollama ps` 确认 7b 是否在加载，在加载就等一会儿重试，不要反复重启服务或重拉模型。
- 验证：/health ok=true、router_mode=live、model_present=true（三模型在列）；/chat 实测“你好，请用一句话介绍你自己”→“你好，我叫Qwen，是来自阿里云的大规模语言模型，很高兴为你服务。”（model=ollama-local，tokens 35/21，耗时 86.1s，$0）；`ollama ps` 见 qwen2.5:7b 845dbda0ea48 在跑（5.1GB，100% CPU）。根盘剩 1.9G。
- 本轮小教训：中途用 `grep "recovery done" ~/recover-ollama-v18.log` 查到一行 `2026-11-30T22:13:09Z`，那是第 101 次的旧行（log 是 tee -a 追加写，旧轮次混在里面），差点误认成本轮已收尾——第 101 次已记过这条，本轮再记一次：查本轮须按 `recovery start 2026-11-30T23:45:29Z` 锚点切段，以实时 `ollama list` 与 `curl /health` 为准，日志只作辅助。

## 第一百零三次换机重起补充（2026-12-01 约 08:29 CST 换机，约 09:20 CST 恢复完成）

- 编号依据：`git log` 核对，仓库里最新提交仍是第 102 次（6d99dcb，约 08:16 完成）；本次换机时间按本机 boot（2026-12-01 08:29:31 CST，uptime -s 2026-12-01 00:29:31 UTC，machine-id be12e95efd11448eb9b6ac2c6b5f61e2）计，即第 122 台机器；本次是第 103 次恢复。注意：第 102 次恢复约 08:16 刚完成，约 08:29 机器就换了，恢复作废，记录已推送未丢；本次派单时本机已是第 122 台，恢复全程未再换机（收尾核对 machine-id 未变）。
- 本次直接跑了 `~/recover-ollama-v18.sh`（exit 0，全程约 28 分钟：00:50:25–01:18:51 UTC）。zstd 本次已装（/usr/bin/zstd），全程没走 apt；cogentco 仍在源里（没走 apt所以没删，下次如需 apt 仍须按 README 重删）。派单时核实：本机 ollama 未装、/health 不通、git HEAD 6d99dcb、根盘可用 6.9G；工作区另有恢复前就存在的改动（.gitignore 已改、jarvis-p6-advtest 与 10_总管知识同步两个未跟踪目录），不是本轮改的，本轮只改 README。
- 其余老步骤一次走通：本地包 sha256 已验 1df9d622…，`zstd -dc` 流式解压到 /usr/local，Ollama 0.40.17；useradd 按脚本形式一次建对（uid 999，video/render 组）；systemd 服务 + 代理 drop-in，服务第一次起就 active（`ollama up after 2 tries`）；0.5b 家目录拷回并 `chown -R ollama:ollama`（脚本 `cp -a /home/hatch/.ollama/models/. 目标/` 拷内容，未触发第 94 次的 models/models 嵌套坑，`ollama list` 当即见到 0.5b）。
- 这次 tar 包解出来的 `/usr/local/lib/ollama` 权限未及在 chmod 前核（脚本直接 `chmod 755`），修后 stat 未单独核、llama-server 以 ollama 用户一次跑通（version 0.9.0-dev，build 1，commit 17701e48d）；770 的教训仍保留——装完先看权限、先以 ollama 用户跑一次 llama-server --version 再往下走，别赌。
- 磁盘时序（第二十次的教训）：开局根盘剩 7.5G（可用 6.9G）；cuda_v12/v13 + vulkan 藏在 /usr/local/lib/ollama 里（约 2.4G，脚本第 4 步已清），装完 Ollama、0.5b 已拷后剩 6.9G 再拉，7b 加载正常、/chat 正常，证明删库安全。拉取期间未重启 ollama 服务（第 15 次教训）。拉完 7b + nomic 后剩 1.9G，/chat 验证后剩 1.9G，全程未触发 ENOSPC。
- 模型：qwen2.5:0.5b a8b0c5157701（家目录拷回，397MB）、qwen2.5:7b 845dbda0ea48（4.7GB，从头重拉，约 24 分钟：00:52–01:16 UTC，全程约 2.5–4.2 MB/s）、nomic-embed-text 0a109f422b47（274MB，7b 之后拉，约 2 分钟），digest 与 S2-4 一致；`ollama list` 三模型齐全。注意：7b 的 partial 文件是稀疏文件，看 du 才是真实进度；别因进度条数字就误判卡死、也别中途杀掉重拉。
- 聊天服务：脚本第 7 步在 7b 拉取前就起了服务（默认模型已是 7b；起服务时 7b 未到，脚本自带的 /chat 测试如期报 model_unavailable——诚实门 503，不出假回复，这是步骤顺序所致、不是故障）。三模型齐后我单独实测：第一次 /chat 一次通过（服务端 latency 68.2 秒，curl 全程 68.3 秒，含 7b 首次加载；curl 超时设 240 秒），未触发 model_unavailable；model_unavailable 的教训仍保留——若报该错，先看 `ollama ps` 确认 7b 是否在加载，在加载就等一会儿重试，不要反复重启服务或重拉模型。
- 验证：/health ok=true、router_mode=live、model_present=true（三模型在列）；/chat 实测“你好，请用一句话介绍你自己”→“你好，我叫Qwen，是来自阿里云的大规模语言模型，很高兴为你服务。”（model=ollama-local，tokens 35/21，耗时 68.2s，$0）；`ollama ps` 见 qwen2.5:7b 845dbda0ea48 在跑（5.1GB，100% CPU）。根盘剩 1.9G。
- 本轮小教训：无。日志锚点仍按 `recovery start 2026-12-01T00:50:25Z` 切段（log 是 tee -a 追加写，旧轮次混在里面），以实时 `ollama list` 与 `curl /health` 为准，日志只作辅助。

## 第一百零四次换机重起补充（2026-12-01 约 09:22 CST 换机，约 10:11 CST 恢复完成）

- 编号依据：`git log` 核对，仓库里最新提交仍是第 103 次（8e86e1f，约 09:21 完成）；本次换机时间按本机 boot（2026-12-01 09:22:14 CST，machine-id 62c2044e7a2c425da554506adce2bb55）计，即第 123 台机器；本次是第 104 次恢复。注意：第 103 次恢复约 09:21:49 刚完成，25 秒后机器就换了，恢复作废，记录已推送未丢；本次派单时本机已是第 123 台，恢复全程未再换机（收尾核对 machine-id 未变）。
- 本次直接跑了 `~/recover-ollama-v18.sh`（exit 0，全程约 27.5 分钟：01:43:04–02:10:33 UTC）。zstd 本次已装（/usr/bin/zstd），全程没走 apt；cogentco 仍在源里（没走 apt所以没删，下次如需 apt 仍须按 README 重删）。派单时核实：本机 ollama 未装、/health 不通（curl exit 7）、git HEAD 8e86e1f、根盘可用 7.0G；工作区另有恢复前就存在的改动（M .gitignore + jarvis-p6-advtest 与 10_总管知识同步两个未跟踪目录），不是本轮改的，本轮只改 README。
- 其余老步骤一次走通：本地包 sha256 已验 1df9d622…，`zstd -dc` 流式解压到 /usr/local，Ollama 0.40.17；useradd 按脚本形式一次建对（uid 999，video/render 组）；systemd 服务 + 代理 drop-in，服务第一次起就 active（`ollama up after 2 tries`）；0.5b 家目录拷回并 `chown -R ollama:ollama`（脚本 `cp -a /home/hatch/.ollama/models/. 目标/` 拷内容，未触发第 94 次的 models/models 嵌套坑，`ollama list` 当即见到 0.5b）。
- 这次 tar 包解出来的 `/usr/local/lib/ollama` 权限未及在 chmod 前核（脚本直接 `chmod 755`），llama-server 以 ollama 用户一次跑通（version 0.9.0-dev，build 1，commit 17701e48d）；770 的教训仍保留——装完先看权限、先以 ollama 用户跑一次 llama-server --version 再往下走，别赌。
- 磁盘时序（第二十次的教训）：开局根盘剩 7.5G（可用 7.0G）；cuda_v12/v13 + vulkan 藏在 /usr/local/lib/ollama 里（约 2.4G，脚本第 4 步已清），装完 Ollama、0.5b 已拷后剩 6.9G 再拉，7b 加载正常、/chat 正常，证明删库安全。拉取期间未重启 ollama 服务（第 15 次教训）。拉完 7b + nomic 后剩 2.0G，/chat 验证后剩 1.9G，全程未触发 ENOSPC。
- 模型：qwen2.5:0.5b a8b0c5157701（家目录拷回，397MB）、qwen2.5:7b 845dbda0ea48（4.7GB，从头重拉，约 22 分钟：01:45–02:07 UTC，前段约 3.0–4.2 MB/s，尾段约 2.6 MB/s）、nomic-embed-text 0a109f422b47（274MB，7b 之后拉，约 2 分钟），digest 与 S2-4 一致；`ollama list` 三模型齐全。注意：7b 的 partial 文件是稀疏文件，看 du 才是真实进度；别因进度条数字就误判卡死、也别中途杀掉重拉。
- 聊天服务：脚本第 7 步在 7b 拉取前就起了服务（默认模型已是 7b；起服务时 7b 未到，脚本自带的 /chat 测试如期报 model_unavailable——诚实门 503，不出假回复，这是步骤顺序所致、不是故障）。三模型齐后我单独实测：第一次 /chat 一次通过（服务端 latency 59.5 秒，curl 全程 60 秒，含 7b 首次加载；curl 超时设 240 秒），未触发 model_unavailable；model_unavailable 的教训仍保留——若报该错，先看 `ollama ps` 确认 7b 是否在加载，在加载就等一会儿重试，不要反复重启服务或重拉模型。
- 验证：/health ok=true、router_mode=live、model_present=true（三模型在列）；/chat 实测“你好，请用一句话介绍你自己”→“你好，我叫Qwen，是来自阿里云的大规模语言模型，很高兴为你服务。”（model=ollama-local，tokens 35/21，耗时 59.5s，$0）；`ollama ps` 见 qwen2.5:7b 845dbda0ea48 在跑（5.1GB，100% CPU）。根盘剩 1.9G。
- 本轮小教训：恢复进行中收到 MEMORY.md 被后台记忆维护改动的提醒（两条 [锁定] 的 v0.1.5/v0.1.6 记录一度被删），随后保护检查又把它们补回来了——与本轮恢复无关，本轮未碰 MEMORY.md。日志锚点按 `recovery start 2026-12-01T01:43:04Z` 切段（log 是 tee -a 追加写，旧轮次混在里面），以实时 `ollama list` 与 `curl /health` 为准，日志只作辅助。

## 第一百零五次换机重起补充（2026-12-01 约 11:19 CST 换机，约 12:18 CST 恢复完成）

- 编号依据：`git log` 核对，仓库里最新提交仍是第 104 次（0700b0f，约 10:13 完成）；本次换机时间按本机 boot（2026-12-01 11:19:37 CST，machine-id f501ebfbabac42f2a2e3713c394a30ac）计，即第 124 台机器；本次是第 105 次恢复。注意：第 104 次恢复约 10:13 刚完成，约 1 小时后机器就换了，恢复作废，记录已推送未丢；本次派单时本机已是第 124 台，恢复全程未再换机（收尾核对 machine-id 未变）。
- 本次直接跑了 `~/recover-ollama-v18.sh`（exit 0，全程约 32.5 分钟：11:45:53–12:18:23 CST）。zstd 本次已装（/usr/bin/zstd 1.5.5），全程没走 apt；cogentco 仍在源里（没走 apt 所以没删，下次如需 apt 仍须按 README 重删）。派单时核实：本机 ollama 未装（command not found）、/health 不通、git HEAD 0700b0f、根盘可用 7.4G；工作区另有恢复前就存在的改动（M .gitignore + jarvis-p6-advtest 与 10_总管知识同步两个未跟踪目录），不是本轮改的，本轮只改 README。
- 其余老步骤一次走通：本地包 sha256 已验 1df9d622…，`zstd -dc` 流式解压到 /usr/local，Ollama 0.40.17；useradd 按脚本形式一次建对（uid 999，video/render 组）；systemd 服务 + 代理 drop-in，服务第一次起就 active（`ollama up after 2 tries`）；0.5b 家目录拷回并 `chown -R ollama:ollama`（脚本 `cp -a /home/hatch/.ollama/models/. 目标/` 拷内容，未触发第 94 次的 models/models 嵌套坑，`ollama list` 当即见到 0.5b）。
- 这次 tar 包解出来的 `/usr/local/lib/ollama` 权限未及在 chmod 前核（脚本直接 `chmod 755`），llama-server 以 ollama 用户一次跑通（version 0.9.0-dev，build 1，commit 17701e48d）；770 的教训仍保留——装完先看权限、先以 ollama 用户跑一次 llama-server --version 再往下走，别赌。
- 磁盘时序（第二十次的教训）：开局根盘剩 7.5G（可用 7.4G）；cuda_v12/v13 + vulkan 藏在 /usr/local/lib/ollama 里（约 2.4G，脚本第 4 步已清），装完 Ollama、0.5b 已拷后剩 7.1G 再拉，7b 拉到 92% 时剩 2.8G，拉完三模型剩 2.1G，全程未触发 ENOSPC。拉取期间未重启 ollama 服务（第 15 次教训）。
- 模型：qwen2.5:0.5b a8b0c5157701（家目录拷回，397MB）、qwen2.5:7b 845dbda0ea48（4.7GB，从头重拉，约 26 分钟，前段约 3.8–7.1 MB/s，中后段约 2.5 MB/s）、nomic-embed-text 0a109f422b47（274MB，7b 之后拉，约 3 分钟），digest 与 S2-4 一致；`ollama list` 三模型齐全。注意：7b 的 partial 文件是稀疏文件，看 du 才是真实进度；别因进度条数字就误判卡死、也别中途杀掉重拉。
- 聊天服务：脚本第 7 步在 7b 拉取前就起了服务（默认模型已是 7b；起服务时 7b 未到，脚本自带的 /chat 测试如期报 model_unavailable——诚实门 503，不出假回复，这是步骤顺序所致、不是故障）。三模型齐后我单独实测：第一次 /chat 一次通过（服务端 latency 65.9 秒，curl 全程 65.9 秒，含 7b 首次加载；curl 超时设 240 秒），未触发 model_unavailable；model_unavailable 的教训仍保留——若报该错，先看 `ollama ps` 确认 7b 是否在加载，在加载就等一会儿重试，不要反复重启服务或重拉模型。
- 验证：/health ok=true、router_mode=live、model_present=true（三模型在列）；/chat 实测“你好，请用一句话介绍你自己”→“你好，我叫Qwen，是来自阿里云的大规模语言模型。”（model=ollama-local，tokens 35/17，耗时 65.9s，$0）；`ollama ps` 见 qwen2.5:7b 845dbda0ea48 在跑（5.1GB，100% CPU）。根盘剩 2.1G。
- 本轮小教训：无。恢复进行中收到三次 MEMORY.md 被后台改动的提醒（Pachat 配对、Grok 暂不加、实验室跟手胜率条等条目），与本轮恢复无关，本轮未碰 MEMORY.md。日志锚点按 `recovery start 2026-12-01T03:45:53Z` 切段（log 是 tee -a 追加写，旧轮次混在里面），以实时 `ollama list` 与 `curl /health` 为准，日志只作辅助。

## 第一百零六次换机重起补充（2026-12-01 约 13:41 CST 换机，约 14:17 CST 恢复完成）

- 编号依据：`git log` 核对，仓库里最新提交仍是第 105 次（1ef236b，约 12:22 完成）；本次换机时间按本机 boot（2026-12-01 13:41:50 CST，machine-id 9bc0f55f467b4c8b8b8df2e529eea4ba）计，即第 125 台机器；本次是第 106 次恢复。注意：第 105 次恢复约 12:22 刚完成，约 1 小时 20 分后机器就换了，恢复作废，记录已推送未丢；本次派单时本机已是第 125 台，恢复全程未再换机（收尾核对 machine-id 未变）。
- 本次未直接跑 `~/recover-ollama-v18.sh`，手工按脚本验证过的步骤走：脚本第 7 步在 7b 拉取前就起服务并测 /chat，默认模型已是 7b 时会如期报 model_unavailable；我改成三模型齐后再起服务、一次测通。全程约 35 分钟（boot 13:41:50 → /chat 通过 14:17:12 CST）。zstd 本次缺失，apt 缓存为空（无 zstd deb），按派单指引直接删 cogentco 走 apt 装 zstd 1.5.5（源文件是 nobody 拥有的 overlay metacopy，rm + tee 重建、只留 azure，备份 ubuntu.sources.bak-cogentco）；开机无 apt 锁进程。派单时核实：本机 ollama 未装、/health 不通、git HEAD 1ef236b、根盘可用 7.5G；工作区另有恢复前就存在的改动（M .gitignore + jarvis-p6-advtest 与 10_总管知识同步两个未跟踪目录），不是本轮改的，本轮只改 README。
- 其余老步骤一次走通：本地包 sha256 已验 1df9d622…，`zstd -dc` 流式解压到 /usr/local，Ollama 0.40.17；useradd 按官方形式一次建对（uid 999，video/render 组，带 `-m -d /usr/share/ollama`）；systemd 服务 + 代理 drop-in，服务第一次起就 active（`ollama up after 1 tries`）；0.5b 家目录拷回并 `chown -R ollama:ollama`（拷内容，未触发第 94 次的 models/models 嵌套坑，`ollama list` 当即见到 0.5b）。
- 这次 tar 包解出来的 `/usr/local/lib/ollama` 权限直接就是 755（chmod 前已核），llama-server 以 ollama 用户一次跑通（version 0.9.0-dev，build 1，commit 17701e48d）；770 的教训仍保留——装完先看权限、先以 ollama 用户跑一次 llama-server --version 再往下走，别赌。
- 磁盘时序（第二十次的教训）：开局根盘剩 7.5G（可用 7.5G）；cuda_v12/v13 + vulkan 藏在 /usr/local/lib/ollama 里（约 2.4G），在拉模型前已清（清前核过 /dev/nvidia* 与 /proc/driver/nvidia 均不存在），清后剩 7.3G 再拉，7b 加载正常、/chat 正常，证明删库安全。拉取期间未重启 ollama 服务（第 15 次教训）。拉完三模型剩 2.1G，/chat 验证后剩 2.1G，全程未触发 ENOSPC。
- 模型：qwen2.5:0.5b a8b0c5157701（家目录拷回，397MB）、qwen2.5:7b 845dbda0ea48（4.7GB，从头重拉，约 28 分钟：05:47–06:15 UTC，前段约 4.1–6.4 MB/s，收尾约 2.0 MB/s）、nomic-embed-text 0a109f422b47（274MB，7b 之后拉，约 2 分钟），digest 与 S2-4 一致；`ollama list` 三模型齐全。注意：7b 的 partial 文件是稀疏文件，看 du 才是真实进度；别因进度条数字就误判卡死、也别中途杀掉重拉。
- 聊天服务：三模型齐后才起（setsid 形式，第 23 次的教训）。起服务那次 exec 报 output_drain_timeout，是已知情况（第 25 次的教训：server.py 子进程还在跑，不是起失败），/health 当即 ok=true，不用杀它。第一次 /chat 一次通过（服务端 latency 94.7 秒，curl 全程 95 秒，含 7b 首次加载；curl 超时设 300 秒），未触发 model_unavailable；model_unavailable 的教训仍保留——若报该错，先看 `ollama ps` 确认 7b 是否在加载，在加载就等一会儿重试，不要反复重启服务或重拉模型。
- 验证：/health ok=true、router_mode=live、model_present=true（三模型在列）；/chat 实测“你好，请用一句话介绍你自己”→“你好，我叫Qwen，是来自阿里云的大规模语言模型，很高兴为你服务。”（model=ollama-local，tokens 35/21，耗时 94.7s，$0）；`ollama ps` 见 qwen2.5:7b 845dbda0ea48 在跑（5.1GB，100% CPU）。根盘剩 2.1G。
- 本轮小教训：轮询拉取进度时 `ollama pull` 的 spinner 输出会刷屏（单次轮询可达 40KB），改用 sleep 检查点（每 9 分钟看一次 du）更省上下文。恢复进行中收到多次 MEMORY.md 被后台改动的提醒（S2-7、三方评审分工、Jarvis 开发决策分级等条目），与本轮恢复无关，本轮未碰 MEMORY.md。

## 第一百零七次换机重起补充（2026-12-01 约 15:29 CST 换机，约 16:18 CST 恢复完成）

- 编号依据：`git log` 核对，仓库里最新提交仍是第 106 次（2d5576f，约 14:17 完成）；本次换机时间按本机 boot（2026-12-01 15:29:09 CST，`who -b` 显示 Dec 1 07:29 UTC，machine-id 07060108dec5454eaa77df1bed4809ca）计，即第 126 台机器；本次是第 107 次恢复。注意：第 106 次恢复约 14:17 刚完成，约 1 小时 12 分后机器就换了，恢复作废，记录已推送未丢；恢复全程未再换机（收尾核对 machine-id 未变）。
- 本次未直接跑 `~/recover-ollama-v18.sh`，手工按脚本验证过的步骤走。本轮新机状态与往轮不同：Ollama 0.40.17 已装、systemd 服务已在跑（15:32:30 CST 起）、代理 drop-in 已在；派单时说 7b 与 nomic 未拉，实测 15:45 时 nomic 已在（0a109f422b47，约 15:42 拉取，疑似 J1 子代理拉的——J1 修复子代理 d2310611 当时正在本机用 0.5b 跑测试，文件在 04_源代码/jarvis-int-1/），0.5b 也已在（a8b0c5157701）；所以本轮只需清 GPU 库 + 拉 7b + 起服务，不用重装 Ollama。J1 的文件与测试全程未动、未干扰；收尾时 `ollama ps` 见 0.5b 仍在跑（J1 测试在用）。
- 这次 tar 包解出来的 `/usr/local/lib/ollama` 权限直接就是 755（chmod 前已核），llama-server 以 ollama 用户一次跑通（version 0.9.0-dev，build 1，commit 17701e48d）；770 的教训仍保留——装完先看权限、先以 ollama 用户跑一次 llama-server --version 再往下走，别赌。
- 磁盘时序（第二十次的教训）：开局根盘剩 7.5G（可用 4.6G）；cuda_v12/v13 + vulkan 藏在 /usr/local/lib/ollama 里（约 2.4G），在拉模型前已清（清前核过 /dev/nvidia* 与 /proc/driver/nvidia 均不存在，且运行中 ollama 进程 maps 里无 cuda/vulkan 映射），清后剩 6.4G 再拉，7b 加载正常、/chat 正常，证明删库安全。拉取期间未重启 ollama 服务（第 15 次教训）。拉完三模型剩 2.1G，/chat 验证后仍 2.1G，全程未触发 ENOSPC。
- 模型：qwen2.5:0.5b a8b0c5157701（已在，397MB）、nomic-embed-text 0a109f422b47（已在，274MB，疑似 J1 拉的）、qwen2.5:7b 845dbda0ea48（4.7GB，从头拉，约 31 分钟：15:46–16:17 CST；检查点 15:55 已拉 1.4G、16:04 2.7G、16:13 4.0G），digest 与 S2-4 一致；`ollama list` 三模型齐全。注意：7b 的 partial 文件是稀疏文件，看 du 才是真实进度；别因进度条数字就误判卡死、也别中途杀掉重拉。
- 聊天服务：三模型齐后才起（setsid 形式，第 23 次的教训）。起服务那次 exec 报 output_drain_timeout，是已知情况（第 25 次的教训：server.py 子进程还在跑，不是起失败），/health 当即 ok=true，不用杀它。另：起服务时输出里夹了一条 `python3: can't open file '/home/hatch/server.py'`——已核实是杂散报错，实际跑着的 server.py（PID 17842）cwd 就是 jarvis-chat 目录、跑的正版 server.py，/health 与 /chat 均通；原因未深究，记一笔，下次若再出现先按 /proc/PID/cwd 核实再处置。第一次 /chat 一次通过（服务端 latency 55.3 秒，curl 全程 55.3 秒，含 7b 首次加载；curl 超时设 300 秒），未触发 model_unavailable；model_unavailable 的教训仍保留——若报该错，先看 `ollama ps` 确认 7b 是否在加载，在加载就等一会儿重试，不要反复重启服务或重拉模型。
- 验证：/health ok=true、router_mode=live、model_present=true（三模型在列）；/chat 实测“你好，请用一句话介绍你自己”→“你好，我叫Qwen，是来自阿里云的大规模语言模型，很高兴为你服务。”（model=ollama-local，tokens 35/21，耗时 55.3s，$0）；`ollama ps` 见 qwen2.5:7b 845dbda0ea48 在跑（5.1GB，100% CPU）。根盘剩 2.1G。
- 本轮小教训：无。恢复进行中收到两次 MEMORY.md 被后台改动的提醒（决策分级第一次回顾完成、J1 决定与汇率预览改口），与本轮恢复无关，本轮未碰 MEMORY.md。

## 第一百零八次换机重起补充（2026-12-01 约 17:28 CST 换机，约 17:54 CST 恢复完成）

- 编号依据：`git log` 核对，仓库里最新提交仍是第 107 次（67f37d1，约 16:18 完成）；本次换机时间按本机 boot（2026-12-01 17:28:15 CST，btime 1796117295，machine-id b6047d66d19142f6add5cc69ac560649）计，即第 127 台机器；本次是第 108 次恢复。注意：第 107 次恢复约 16:18 刚完成，约 17:28 机器就换了，恢复作废，记录已推送未丢；恢复全程未再换机（收尾核对 machine-id 未变）。
- 本次与往轮不同：按 2026-12-01 J1 决定，聊天走 0.5b 快速档，拆任务走 7b 尚未落地——本轮只恢复 0.5b，不拉 7b、不拉 nomic；`04_源代码/jarvis-s2-2/config.yaml` 里 `providers.ollama-local.model` 由 `qwen2.5:7b` 改为 `qwen2.5:0.5b`（README 记载的换模型标准做法：只改这一行，业务代码不动），改动随恢复记录一起提交。
- zstd 本次缺失，apt 缓存为空（无 zstd deb）；按第 106 次的办法直接删 cogentco 走 apt 装 zstd 1.5.5（源文件是 nobody 拥有的 overlay metacopy，rm + tee 重建、只留 azure，备份 ubuntu.sources.bak-cogentco；sed -i 就地改写会报 Permission denied，第 27 次的教训）；开机无 apt 锁进程。
- 其余老步骤一次走通：本地包 sha256 已验 1df9d622…，`zstd -dc` 流式解压到 /usr/local，Ollama 0.40.17；useradd 按官方形式一次建对（`useradd -u 999 -U -m -d /usr/share/ollama -s /usr/sbin/nologin ollama`，带 `-m -d`；另加 video/render 组，uid 999 超出 UID_MIN 范围报了一行 warning，不影响）；systemd 服务 + 代理 drop-in（取自 /etc/environment），服务第一次起就 active；0.5b 家目录拷回并 `chown -R ollama:ollama`（绝对路径 `cp -a /home/hatch/.ollama/models/. 目标/` 拷内容，未触发第 94 次的 models/models 嵌套坑，`ollama list` 当即见到 0.5b）。
- 这次 tar 包解出来的 `/usr/local/lib/ollama` 权限直接就是 755（chmod 前已核），llama-server 以 ollama 用户一次跑通（version 0.9.0-dev，build 1，commit 17701e48d）；770 的教训仍保留——装完先看权限、先以 ollama 用户跑一次 llama-server --version 再往下走，别赌。
- 磁盘时序（第二十次的教训）：开局根盘剩 7.5G；cuda_v12/v13 + vulkan 藏在 /usr/local/lib/ollama 里（约 2.4G，清之前核过 /dev/nvidia* 与 /proc/driver/nvidia 均不存在），装完 Ollama 后先清、清后剩 7.3G；0.5b 已拷回、无需重拉，全程未触发 ENOSPC。
- 模型：qwen2.5:0.5b a8b0c5157701（家目录拷回，397MB），digest 与 S2-4 一致；`ollama list` 只有 0.5b 一个模型（7b 与 nomic 本轮未拉，拆任务走 7b 尚未落地）。
- 聊天服务：0.5b 就位后才起（setsid 形式，第 23 次的教训）。起服务那次 exec 报 output_drain_timeout，是已知情况（第 25 次的教训：server.py 子进程还在跑，不是起失败），/health 当即 ok=true，不用杀它。第一次 /chat 一次通过（服务端 latency 6.6 秒，curl 全程 6.7 秒；curl 超时设 300 秒），未触发 model_unavailable；model_unavailable 的教训仍保留——若报该错，先看 `ollama ps` 确认模型是否在加载，在加载就等一会儿重试，不要反复重启服务或重拉模型。
- 验证：/health ok=true、router_mode=live、model_present=true（models 列只有 qwen2.5:0.5b）；/chat 实测“你好，请用一句话介绍你自己”→“我是Qwen，由阿里云研发的超大规模语言模型，具备理解和生成自然语言的能力。”（model=ollama-local，tokens 35/22，耗时 6.6s，$0）；`ollama ps` 见 qwen2.5:0.5b a8b0c5157701 在跑（486MB，100% CPU）。根盘剩 7.0G。
- 本轮小教训：无。

## 第一百零九次换机重起补充（2026-12-01 约 19:26 CST 换机，约 19:56 CST 恢复完成）

- 编号依据：`git log` 核对，仓库里最新提交仍是第 108 次（681163b，约 17:54 完成）；本次换机时间按本机 boot（2026-12-01 19:25:59 CST，machine-id 226a3763d2e5471e951b7a0128fb6039）计，即第 128 台机器；本次是第 109 次恢复。注意：第 108 次恢复约 17:54 刚完成，约 19:26 机器就换了，恢复作废，记录已推送未丢；恢复全程未再换机（收尾核对 machine-id 未变）。
- 本次与 108 次相同：按 2026-12-01 J1 决定，聊天走 0.5b 快速档，拆任务走 7b 尚未落地——本轮只恢复 0.5b，不拉 7b、不拉 nomic；`04_源代码/jarvis-s2-2/config.yaml` 里 `providers.ollama-local.model` 已是 `qwen2.5:0.5b`（108 次提交的改动），本轮 config.yaml 无改动，只提交 README.md。
- zstd 本次已装（1.5.5），开机无 apt 锁进程；cogentco 仍在源里，全程没走 apt 所以没删——下次如需 apt 仍须按 README 重删（源文件是 nobody 拥有的 overlay metacopy，就地改写会报 Permission denied，第 27 次的教训）。
- 其余老步骤一次走通：本地包 sha256 已验 1df9d622…，`zstd -dc` 流式解压到 /usr/local，Ollama 0.40.17；useradd 按官方形式一次建对（`useradd -r -s /bin/false -U -m -d /usr/share/ollama ollama`，uid 999，带 `-m -d`；另加 video/render 组，第 21 次的坑没重现）；systemd 服务 + 代理 drop-in（取自 /etc/environment），服务第一次起就 active；0.5b 家目录拷回并 `chown -R ollama:ollama`（拷内容，未触发 models/models 嵌套坑，`ollama list` 当即见到 0.5b）。
- 这次 tar 包解出来的 `/usr/local/lib/ollama` 权限直接就是 755（chmod 前已核），llama-server 以 ollama 用户一次跑通（version 0.9.0-dev，build 1，commit 17701e48d）；770 的教训仍保留——装完先看权限、先以 ollama 用户跑一次 llama-server --version 再往下走，别赌。
- 磁盘时序（第二十次的教训）：开局根盘剩 6.9G；cuda_v12/v13 + vulkan 藏在 /usr/local/lib/ollama 里（约 2.4G：cuda_v12 1.3G、cuda_v13 1.1G、vulkan 39M，清之前核过 /dev/nvidia* 与 /proc/driver/nvidia 均不存在），装完 Ollama 后先清、清后剩 6.8G；0.5b 已拷回、无需重拉，全程未触发 ENOSPC。
- 模型：qwen2.5:0.5b a8b0c5157701（家目录拷回，397MB），digest 与 S2-4 一致；`ollama list` 只有 0.5b 一个模型（7b 与 nomic 本轮未拉，拆任务走 7b 尚未落地）。
- 聊天服务：0.5b 就位后才起（setsid 形式，第 23 次的教训）。起服务那次 exec 报 output_drain_timeout，是已知情况（第 25 次的教训：server.py 子进程还在跑，不是起失败），/health 当即 ok=true，不用杀它。第一次 /chat 一次通过（服务端 latency 6.5 秒，curl 全程 6.6 秒；curl 超时设 300 秒），未触发 model_unavailable；model_unavailable 的教训仍保留——若报该错，先看 `ollama ps` 确认模型是否在加载，在加载就等一会儿重试，不要反复重启服务或重拉模型。
- 验证：/health ok=true、router_mode=live、model_present=true（models 列只有 qwen2.5:0.5b）；/chat 实测“你好，请用一句话介绍你自己”→“我是来自阿里云的超大规模语言模型，我叫通义千问。”（model=ollama-local，tokens 35/18，耗时 6.5s，$0）；`ollama ps` 见 qwen2.5:0.5b a8b0c5157701 在跑（486MB，100% CPU）。根盘剩 6.6G。
- 本轮小教训：无。

## 第一百一十次换机重起补充（2026-12-01 约 21:30 CST 换机，约 21:33 CST 恢复完成）

- 编号依据：`git log` 核对，仓库里最新提交仍是第 109 次（3f4e29c，约 19:57 完成）；本次换机时间按本机 boot（2026-12-01 21:29:50 CST，btime 1796131790，machine-id a525746a0bab47f6bd3708ebf7e2f244）计，即第 129 台机器；本次是第 110 次恢复。注意：第 109 次恢复约 19:57 刚完成，约 21:30 机器就换了，恢复作废，记录已推送未丢；恢复全程未再换机（收尾核对 machine-id 未变）。
- 本次恢复由 J1 第四修复轮的子代理按 README 快路（v18 脚本）完成，我只做核实与记录，未重做恢复步骤：0.5b 家目录拷回（a8b0c5157701）、nomic-embed-text 重拉（0a109f422b47，274MB）、7b 故意未拉（拆任务走 7b 尚未落地）；`04_源代码/jarvis-s2-2/config.yaml` 里 `providers.ollama-local.model` 已是 `qwen2.5:0.5b`（108 次提交的改动），本轮 config.yaml 无改动，只提交 README.md。
- 模型：qwen2.5:0.5b a8b0c5157701（家目录拷回，397MB）、nomic-embed-text 0a109f422b47（重拉，274MB），digest 与 S2-4 一致；`ollama list` 只有这两个模型（7b 本轮未拉）。
- 聊天服务：服务重起于 21:33 CST（进程 PID 3547，setsid 形式，第 23 次的教训）；/health 当即 ok=true。第一次 /chat 在重起后约 21:33 通过（事件链 latency 5.6 秒，未触发 model_unavailable）；我本次核实调用 22:12 CST 也一次通过（服务端 latency 5.7 秒，curl 全程 5.8 秒；curl 超时设 300 秒）。model_unavailable 的教训仍保留——若报该错，先看 `ollama ps` 确认模型是否在加载，在加载就等一会儿重试，不要反复重启服务或重拉模型。
- 验证：/health ok=true、router_mode=live、model_present=true（models 列有 nomic-embed-text:latest 与 qwen2.5:0.5b）；/chat 实测“你好，请用一句话介绍你自己”→“我是阿里云自主研发的超大规模语言模型，我叫通义千问。”（model=ollama-local，tokens 35/18，耗时 5.7s，$0）；`ollama ps` 见 qwen2.5:0.5b a8b0c5157701（486MB）与 nomic-embed-text 0a109f422b47（389MB）均在跑。根盘剩 6.2G。
- 本轮小教训：无。J1 第四修复轮的文件（server.py、tests/test_int_1.py、集成轮-J1-记录.md、回归日志）全程未动、未提交；换机时正在跑的回归被中断，恢复后由修复子代理自行处理。

## 第一百一十一次换机重起补充（2026-12-02 约 05:30 CST 换机，约 06:15 CST 恢复完成）

- 编号依据：`git log` 核对，仓库里最新提交仍是第 110 次（8643c69，约 21:33 完成）；本次换机时间按本机 boot（2026-12-02 05:30:15 CST，machine-id 0889e90d20aa436b8678ab51861b79a1）计，即第 133 台机器；本次是第 111 次恢复。注意：第 110 次恢复约 21:33 刚完成，之后约 02:01 换成第 131 台、约 03:40 换成第 132 台、约 05:30 又换成第 133 台，中间两台均未及恢复就换掉了（03:11–05:11 各轮均只记录、未开始恢复）；恢复全程未再换机（收尾核对 machine-id 未变）。
- 本次恢复由 J1 第四修复轮虚拟机重测的子代理按 README 快路（trimmed v18 脚本）完成，我只做核实与记录：0.5b 家目录拷回（a8b0c5157701）、nomic 本轮未拉（子代理按简报跳过；聊天服务不需要 nomic）、7b 故意未拉（拆任务走 7b 尚未落地）；`04_源代码/jarvis-s2-2/config.yaml` 里 `providers.ollama-local.model` 已是 `qwen2.5:0.5b`（108 次提交的改动），本轮 config.yaml 无改动。
- 模型：`ollama list` 只有 qwen2.5:0.5b a8b0c5157701（家目录拷回，397MB），digest 与 S2-4 一致。
- 聊天服务：服务重起于约 06:15 CST（setsid 形式，第 23 次的教训）；/health 当即 ok=true。第一次 /chat 在重起后通过（4.8 秒，未触发 model_unavailable）；我本次核实调用 06:23 CST 也一次通过（服务端 latency 2.3 秒；curl 超时设 300 秒）。model_unavailable 的教训仍保留——若报该错，先看 `ollama ps` 确认模型是否在加载，在加载就等一会儿重试，不要反复重启服务或重拉模型。
- 验证：/health ok=true、router_mode=live、model_present=true（models 列只有 qwen2.5:0.5b）；/chat 实测“你好，请用一句话介绍你自己”→“你好，我是来自阿里云的Qwen模型，我叫通义千问。”（model=ollama-local，tokens 35/19，耗时 2.3s，$0）；`ollama ps` 见 qwen2.5:0.5b a8b0c5157701 在跑。根盘剩 6.6G。
- 本轮小教训：无。J1 第四修复轮虚拟机重测（21 轮全绿，BUG-1 3/3、BUG-2 2/2、BUG-4 7/7、C-5 写侧去重通过、P4 test_4 与 J1 套件 38/38 全绿）在本机 18001 临时端口完成；注意 test_p4.py 的 fresh_db() 会清空同一复制件的对话库（已记入重测汇总，原始逐轮记录未丢）。

## 第一百一十二次换机重起补充（2026-12-02 约 17:26 CST 换机，约 18:38 CST 恢复完成）

- 编号依据：`git log` 核对，仓库里最新提交仍是第 111 次（46245b2，约 06:15 完成）；本次换机时间按本机 boot（2026-12-02 17:26:17 CST，machine-id 1a10e20f702e4bdc95af0f1b67b76ce2）计，即第 137 台机器；本次是第 112 次恢复。注意：第 111 次恢复约 06:15 刚完成，之后约 11:40 换成第 134 台、约 13:29 换成第 135 台、约 15:27 换成第 136 台、约 17:26 换成第 137 台，中间三台均未及恢复就换掉了（各轮均只记录、未开始恢复），聊天自约 06:15 至本轮约 18:12 一直未通；恢复全程未再换机（收尾核对 machine-id 未变）。
- 本次恢复由大车按 README 快路（v18 脚本改日志为 recover-ollama-v112.log）完成：本地包 sha256 已验 1df9d622…，zstd 1.5.5 已装（未走 apt，cogentco 未删也未用）、Ollama 0.40.17 解压到 /usr/local、chmod 755 /usr/local/lib/ollama、建 ollama 用户（uid 999，video/render 组）+ systemd 服务 + 代理 drop-in、删 cuda_v12/v13 + vulkan（约 2.4G）；0.5b 家目录拷回（a8b0c5157701）、7b 重拉（845dbda0ea48，4.7GB，约 2.6MB/s，约 28 分钟）、nomic 重拉（0a109f422b47，274MB）；`04_源代码/jarvis-s2-2/config.yaml` 里 `providers.ollama-local.model` 已是 `qwen2.5:0.5b`，本轮 config.yaml 无改动，只提交 README.md。
- 模型：`ollama list` 三模型齐全——qwen2.5:0.5b a8b0c5157701（397MB）、qwen2.5:7b 845dbda0ea48（4.7GB）、nomic-embed-text 0a109f422b47（274MB），digest 与 S2-4 一致。
- 聊天服务：服务重起于约 18:12 CST（nohup python3 server.py，PID 9842）；/health 当即 ok=true。第一次 /chat 在重起后通过（服务端 latency 4.657 秒，未触发 model_unavailable）；我本次核实调用 18:40 CST 也一次通过（服务端 latency 6.6 秒；curl 超时设 300 秒）。model_unavailable 的教训仍保留——若报该错，先看 `ollama ps` 确认模型是否在加载，在加载就等一会儿重试，不要反复重启服务或重拉模型。
- 验证：/health ok=true、router_mode=live、model_present=true（models 列有 nomic-embed-text:latest、qwen2.5:7b、qwen2.5:0.5b）；/chat 实测“你好，请用一句话介绍你自己”→“我是阿里云自主研发的超大规模语言模型，我叫通义千问。”（model=ollama-local，tokens 35/18，耗时 6.6s，$0）；`ollama ps` 见 qwen2.5:0.5b a8b0c5157701 在跑。根盘剩 1.9G。
- 本轮小教训：18:11 快照轮在我恢复中途核实过本机，当时只见 0.5b、/chat 已通（6.3 秒），属恢复进行中的中间态，不是少模型；7b 与 nomic 随后拉完，三模型齐全才算恢复完成。

## 第一百一十三次换机重起补充（2026-12-04 约 10:09 CST 换机，约 12:40 CST 恢复完成）

- 编号依据：`git log` 核对，仓库里最新提交仍是第 112 次（b1acc09，2026-12-02 约 19:08 完成）；本次换机时间按本机 boot（2026-12-04 10:09:52 CST，machine-id b83bf996162049748b74f393e3b5b170）计，即第 170 台机器；本次是第 113 次恢复。注意：第 112 次恢复 2026-12-02 约 19:08 完成，之后约 08:03 换成第 167 台、约 08:33 换成第 168 台、约 08:56 换成第 169 台、约 10:09 换成第 170 台，中间三台均未及恢复就换掉了（各轮均只记录、未开始恢复）；恢复全程未再换机（收尾核对 machine-id 未变）。
- 本次特殊：Ollama 与三模型已在 11:12–11:42 CST 由先行恢复装好（ollama serve 03:12 UTC 起，`ollama list` 三模型齐全，/health ok、/chat 首测 6.9 秒通过，见 11:41 快照轮日志），但聊天服务在 12:11 前停了（server.log 仅有 11:12 启动记录，进程已不在，/health 连接被拒）；我本次只重起服务并重新验证，未重装 Ollama、未重拉模型。服务停的原因未查到确证——推测先行恢复用普通 nohup 起服务、被 exec 会话清理杀掉（第 23/25 次的教训）；本次用 setsid 形式重起。
- 先行恢复已做完的部分（本轮未动，只核实）：Ollama 0.40.17 在，ollama 用户与 systemd 服务 + 代理 drop-in 在，服务 active；`04_源代码/jarvis-s2-2/config.yaml` 里 `providers.ollama-local.model` 已是 `qwen2.5:0.5b`（J1 决定聊天走 0.5b 快速档），本轮 config.yaml 无改动，只提交 README.md。
- 模型：`ollama list` 三模型齐全——qwen2.5:0.5b a8b0c5157701（397MB）、qwen2.5:7b 845dbda0ea48（4.7GB）、nomic-embed-text 0a109f422b47（274MB），digest 与 S2-4 一致。
- 聊天服务：服务重起于约 12:39 CST（setsid 形式，PID 20056，第 23 次的教训）；/health 当即 ok=true。第一次 /chat 在先行恢复时通过（6.9 秒，未触发 model_unavailable）；我本次核实调用 12:40 CST 也一次通过（服务端 latency 5.389 秒，curl 全程 5.6 秒；curl 超时设 180 秒）。model_unavailable 的教训仍保留——若报该错，先看 `ollama ps` 确认模型是否在加载，在加载就等一会儿重试，不要反复重启服务或重拉模型。
- 验证：/health ok=true、router_mode=live、model_present=true（models 列有 nomic-embed-text:latest、qwen2.5:7b、qwen2.5:0.5b）；/chat 实测“你好，请用一句话介绍你自己”→“我是来自阿里云的超大规模语言模型，我叫通义千问。”（model=ollama-local，tokens 35/18，耗时 5.4s，$0）；`ollama ps` 见 qwen2.5:0.5b a8b0c5157701 在跑（486MB，100% CPU）。根盘剩 2.0G。
- 本轮小教训：先行恢复的服务没撑过一小时就停了，疑似普通 nohup 起法被会话清理杀掉；重起务必用 setsid 形式。J1 第五修复轮的文件（server.py、tests/test_int_1.py、集成轮-J1-记录.md）全程未动、未提交——用户 2026-12-04 12:32 定“先不发”，本次只提交 README.md。

## 换机重起补充（2026-12-08 约 15:51 换机，约 16:22 恢复完成）

- 注意：本次恢复中途换机一次。第一台机（machine-id 8304aa0fa8da4168acd8a42bb8a85a8e，boot 约 06:11 UTC）上已装好 Ollama、验过 0.5b、7b 拉到约 19%，约 07:51 UTC 换机，恢复中断、根盘清空；本次直接在当前新机（machine-id fdef9db81df64e359197f6bcd9c16dff，boot 07:51 UTC）上从头恢复。两台机的序号均未核实，不编；本次也不编序号。
- zstd：apt 缓存里已有 zstd_1.5.5+dfsg2-2ubuntu0.1 的 deb，dpkg-deb -x 取出即用，全程没走 apt（当时 os-intent 重放进程占着 apt 锁）。教训：apt 缓存（/var/cache/apt/archives）随 /home 存活，换机后还在，先查缓存再想别的办法。
- 其余老步骤一次走通：本地包 sha256 已验 1df9d622…，zstd -dc 流式解压到 /usr/local，Ollama 0.40.17；useradd 按官方形式一次建对（useradd -r -s /bin/false -U -m -d /usr/share/ollama ollama，带 -m -d）；systemd 服务 + 代理 drop-in（取自 /etc/environment），服务第一次起就 active；0.5b 家目录拷回并 chown -R ollama:ollama。
- 与之前相同：这次 tar 包解出来的 /usr/local/lib/ollama 权限又是 770，起服务前 chmod 755 修掉，之后 ollama 用户跑 llama-server --version（0.9.0-dev）一次通过。教训不变：每次装完先看权限、先以 ollama 用户跑一次 llama-server --version 再往下走，别赌。
- 磁盘：这次根盘开局剩 7.5G，装完 Ollama 后剩 5.6G；拉模型前先清了 cuda_v12/v13 + vulkan（约 2.4G，清之前核过 /dev/nvidia* 与 /proc/driver/nvidia 均不存在），清后 df 一度只显示 5.7G、过一会儿才回到 7.5G——overlay 记账有延迟，别被单次读数吓到（第 28 次的抖动教训）。拉取期间未重启 ollama 服务（第 15 次教训）。
- 模型：qwen2.5:0.5b a8b0c5157701（家目录拷回，397MB）、qwen2.5:7b 845dbda0ea48（4.7GB，重拉，约 28 分钟，约 2.6–3.6 MB/s）、nomic-embed-text 0a109f422b47（274MB，重拉，约 90 秒），digest 与 S2-4 一致；ollama list 三模型齐全。注意：7b 的 partial 文件是稀疏文件，看 du 才是真实进度。
- 聊天服务：三模型齐后才起（默认模型现为 0.5b，2026-12-01 J1 决定改走快速档；7b 未到之前起服务 /chat 会报 503），setsid 形式（第 23 次的教训）。验证：/health ok=true、model_present=true（三模型在列）；/chat 实测“你好，请用一句话介绍你自己”→“我是来自阿里云的超大规模语言模型，我叫通义千问。”（model=ollama-local，tokens 35/18，耗时 3.8s，$0）；又验一次“你好”→正常回复（30/19 token，1.1s，$0）；ollama ps 见 qwen2.5:0.5b 在跑（486MB，100% CPU）。根盘剩 2.0G。

## 换机重起补充（2026-12-09 约 14:52 CST 换机，约 15:30 CST 恢复完成）

- 本机 machine-id cf7f56fe91184926bf7c5672e2d74996（boot 约 2026-12-09 06:52 UTC）。此前 2026-12-08 16:23 全量恢复完成（提交 9000d8b）后不久换机作废，其后又换过机器，本次在当前机器上从头恢复；中间机器无完成记录，不编。
- zstd 本次没装，开机有 os-intent 重放进程在跑 apt-get（占 apt/dpkg 锁），不要杀它；按第 14 次的办法 `dpkg-deb -x /var/cache/apt/archives/zstd_1.5.5+dfsg2-2ubuntu0.1_amd64.deb /tmp/zstd-pkg && cp /tmp/zstd-pkg/usr/bin/zstd /usr/bin/zstd`，zstd 1.5.5 到手，全程没走 apt。cogentco 已删（备份 ubuntu.sources.bak-cogentco；rm + tee 重建，URIs 行只留 azure，核对文件后确认，见第 27/52 次教训）。
- 本地包 sha256 已验 1df9d622…（家目录留存的 GitHub Releases 同一文件），`zstd -dc` 流式解压到 /usr/local（解压写 `-C /usr/local`，解完先 `ls /usr/local/bin/ollama` 核对位置，见第 53 次教训），Ollama 0.40.17；useradd 按官方形式一次建对（`useradd -r -s /bin/false -U -m -d /usr/share/ollama ollama`，带 `-m -d`，第 21/31 次的坑没重现）；systemd 服务 + 代理 drop-in（取自 /etc/environment），服务第一次起就 active；0.5b 家目录拷回并 `chown -R ollama:ollama`（`cp -a ~/.ollama/models/. 目标/` 拷内容，第 48 次的 models/models 嵌套坑没重现）。
- 与第 22/23/25/28/30/44/50/55 次相同：这次 tar 包解出来的 `/usr/local/lib/ollama` 权限又是 770，起服务前 `chmod 755` 修掉，之后 ollama 用户跑 llama-server --version（0.9.0-dev）一次通过。教训不变：每次装完先看权限、先以 ollama 用户跑一次 llama-server --version 再往下走，别赌。
- 磁盘时序（第二十次的教训）：开局根盘剩 7.4G，装完 Ollama 后剩 6.9G；拉模型前先清了 cuda_v12（1.3G）/cuda_v13（1.1G）+ vulkan（39M）（清之前核过 /dev/nvidia* 与 /proc/driver/nvidia 均不存在），7b 加载与 /chat 正常，证明删库安全。拉取期间未重启 ollama 服务（第 15 次教训）。
- 模型：qwen2.5:0.5b a8b0c5157701（家目录拷回，380M）、nomic-embed-text 0a109f422b47（274MB，重拉，约 15 秒）、qwen2.5:7b 845dbda0ea48（4.7GB，重拉，约 27.3 分钟，约 2.5–2.9 MB/s），digest 与 S2-4 一致；`ollama list` 三模型齐全。注意：7b 的 partial 文件是稀疏文件，看 du 才是真实进度；别因进度条数字就误判卡死、也别中途杀掉重拉。
- 聊天模型配置：`../jarvis-s2-2/config.yaml` 的 `providers.ollama-local.model` 为 `qwen2.5:0.5b`（J1 决定：聊天走 0.5b 快速档；7b 已拉齐备用，拆任务走 7b 尚未落地）。本次恢复时该行已是 0.5b，无需改动。
- 聊天服务：7b 拉取期间先起（聊天走 0.5b，不必等 7b；不动 Ollama 服务），setsid 形式（第 23 次的教训）。起服务那次 exec 报 output_drain_timeout，是已知情况（第 25 次的教训：server.py 子进程还在跑，不是起失败），/health 当即 ok=true，不用杀它。验证：/health ok=true、model_present=true（7b 拉完后三模型在列）；/chat 实测"你好，请用一句话介绍你自己"→"你好，我是阿里云的Qwen模型，由阿里云自主研发的超大规模语言模型。"（model=ollama-local，tokens 35/21，耗时 6.5s，$0）；三模型齐后又验"你好"→正常回复（tokens 30/17，耗时 5.4s，$0）；`ollama ps` 见 qwen2.5:0.5b a8b0c5157701 在跑（486MB，100% CPU）。根盘剩 2.1G。

## 换机重起补充（2026-12-10 约 20:44 CST 换机，约 21:18 CST 恢复完成）

- 注意：本次恢复中途换机一次。第一台机（machine-id 726f1dfb88d34318909cfc76a45e3eeb，boot 2026-12-10 18:35:59 CST）上已装好 Ollama、服务 active、`ollama list` 见 0.5b，起聊天服务时换机（服务重启中断），根盘清空；本次直接在当前新机（machine-id b1aac3b324314638b1701332046258dc，boot 2026-12-10 20:44:34 CST）上从头恢复。两台机的序号均未核实，不编；本次也不编序号。
- 本次特殊约束：宿主上 QEMU 同花顺虚拟机并行运行（约 3GB 内存），全程未停 QEMU、未动其文件；7b 只拉取落盘、未主动加载运行，/chat 验证走 0.5b。
- zstd：第一台机已装（1.5.5）；新机缺失，开机有 os-intent 重放进程在跑 apt-get（占 apt 锁），不要杀它；按第 14 次的办法 `dpkg-deb -x /var/cache/apt/archives/zstd_1.5.5+dfsg2-2ubuntu0.1_amd64.deb /tmp/zstd-pkg && cp /tmp/zstd-pkg/usr/bin/zstd /usr/bin/zstd`，zstd 1.5.5 到手，全程没走 apt。
- 其余老步骤一次走通：本地包 sha256 已验 1df9d622…，`zstd -dc` 流式解压到 /usr/local（解压写 `-C /usr/local`，解完先 `ls /usr/local/bin/ollama` 核对位置，见第 53 次教训），Ollama 0.40.17；useradd 按官方形式一次建对（`useradd -r -s /bin/false -U -m -d /usr/share/ollama ollama`，带 `-m -d`，uid 999，另加 video/render 组，第 21/31 次的坑没重现）；systemd 服务 + 代理 drop-in（取自 /etc/environment），服务第一次起就 active；0.5b 家目录拷回并 `chown -R ollama:ollama`（`cp -a /home/hatch/.ollama/models/. 目标/` 拷内容，第 48/94 次的 models/models 嵌套坑没重现，`ollama list` 当即见到 0.5b）。
- 两台机 tar 包解出来的 `/usr/local/lib/ollama` 权限直接就是 755（chmod 前已核），llama-server 以 ollama 用户一次跑通（version 0.9.0-dev，build 1，commit 17701e48d）；770 的教训仍保留——每次装完先看权限、先以 ollama 用户跑一次 llama-server --version 再往下走，别赌。
- 磁盘时序（第二十次的教训）：新机开局根盘剩 7.5G，装完 Ollama 后剩 5.6G；拉模型前先清了 cuda_v12（1.3G）/cuda_v13（1.1G）+ vulkan（39M）（清之前核过 /dev/nvidia* 与 /proc/driver/nvidia 均不存在），清后剩 7.1G 再拉，0.5b 加载与 /chat 正常，证明删库安全。拉取期间未重启 ollama 服务（第 15 次教训）。三模型拉完剩 1.5G，全程未触发 ENOSPC。
- 模型：qwen2.5:0.5b a8b0c5157701（家目录拷回，397MB）、qwen2.5:7b 845dbda0ea48（4.7GB，重拉，约 28 分钟：检查点 20:55 CST 已拉 1.3G、21:04 2.8G、21:13 4.1G，约 2.5–4.1 MB/s）、nomic-embed-text 0a109f422b47（274MB，7b 之后拉，约 1 分钟），digest 与 S2-4 一致；`ollama list` 三模型齐全。注意：7b 的 partial 文件是稀疏文件，看 du 才是真实进度；别因进度条数字就误判卡死、也别中途杀掉重拉。本次 7b 拉完未加载（QEMU 并行占内存），`ollama ps` 只见 0.5b。
- 聊天模型配置：`../jarvis-s2-2/config.yaml` 的 `providers.ollama-local.model` 为 `qwen2.5:0.5b`（J1 决定：聊天走 0.5b 快速档；7b 已拉齐备用，拆任务走 7b 尚未落地）。本次恢复时该行已是 0.5b，无需改动。
- 聊天服务：0.5b 就位后、7b 拉取前先起（聊天走 0.5b，不必等 7b；不动 Ollama 服务），setsid 形式（第 23 次的教训）。起服务那次 exec 报 output_drain_timeout，是已知情况（第 25 次的教训：server.py 子进程还在跑，不是起失败），/health 当即 ok=true，不用杀它；输出里又夹了一条 `python3: can't open file '/home/hatch/server.py'` 杂散报错（第 100/107 次同款），实际 server.py 进程 cwd 就是 jarvis-chat 目录，/health 与 /chat 均通。验证：/health ok=true、router_mode=live、model_present=true（7b 拉完后三模型在列）；/chat 实测"你好，请用一句话介绍你自己"→"我是阿里云自主研发的超大规模语言模型，我叫通义千问。"（model=ollama-local，tokens 35/18，耗时 7.5s，$0；curl 超时设 180 秒，第一次一次通过，未触发 model_unavailable）；`ollama ps` 见 qwen2.5:0.5b a8b0c5157701 在跑（486MB，100% CPU）。根盘剩 1.5G。

## 换机重起补充（2026-12-10 22:36 换机，约 23:11 恢复完成）

- 背景：上一轮恢复（提交 1ef6590）21:18 完成并验证，但宿主 22:36:04 CST 又换一台，根盘清零、Ollama 与服务再次消失；用户选定的 B 档（0.5b+7b+nomic）授权不变，本次在新机从头重做。两台机的序号均未核实，不编。
- 本次特殊约束：宿主上 QEMU 同花顺虚拟机并行运行，全程未停 QEMU、未动其文件；7b 只拉取落盘、未主动加载运行，/chat 验证走 0.5b。
- zstd：新机缺失，开机有 os-intent 重放进程在跑 apt-get update（占 apt 锁），不要杀它；按第 14 次的办法 `dpkg-deb -x /var/cache/apt/archives/zstd_1.5.5+dfsg2-2ubuntu0.1_amd64.deb /tmp/zstd-pkg && cp /tmp/zstd-pkg/usr/bin/zstd /usr/bin/zstd`，zstd 1.5.5 到手，全程没走 apt。
- 其余老步骤一次走通：本地包 sha256 已验 1df9d622…，`zstd -dc` 流式解压到 /usr/local（`-C /usr/local`，解完 `ls /usr/local/bin/ollama` 核对位置），Ollama 0.40.17；useradd 按官方形式一次建对（`useradd -r -s /bin/false -U -m -d /usr/share/ollama ollama`，带 `-m -d`，uid 999，另加 video/render 组，第 21/31 次的坑没重现）；systemd 服务 + 代理 drop-in（取自 /etc/environment），服务第一次起就 active；0.5b 家目录拷回并 `chown -R ollama:ollama`（`cp -a /home/hatch/.ollama/models/. 目标/` 拷内容，models/models 嵌套坑没重现，`ollama list` 当即见到 0.5b）。
- 本次 tar 包解出来的 `/usr/local/lib/ollama` 权限是 770（上一轮两台机是 755），起服务前 `chmod 755` 修掉，之后 ollama 用户跑 llama-server --version（0.9.0-dev，build 1，commit 17701e48d）一次通过。教训不变：每次装完先看权限、先以 ollama 用户跑一次 llama-server --version 再往下走，别赌。
- 磁盘时序（第二十次的教训）：新机开局根盘剩 7.5G，装完 Ollama 后剩 5.6G；拉模型前先清了 cuda_v12（1.3G）/cuda_v13（1.1G）+ vulkan（39M）（清之前核过 /dev/nvidia* 与 /proc/driver/nvidia 均不存在），清后剩 7.3G 再拉，0.5b 加载与 /chat 正常，证明删库安全。拉取期间未重启 ollama 服务（第 15 次教训）。三模型拉完剩 1.6G，全程未触发 ENOSPC。
- 模型：qwen2.5:0.5b a8b0c5157701（家目录拷回，397MB）、qwen2.5:7b 845dbda0ea48（4.7GB，重拉约 30 分钟：22:49 CST 检查点 33%、1.6GB，约 3.0–4.1 MB/s）、nomic-embed-text 0a109f422b47（274MB，7b 之后拉，约 1 分钟），digest 与 S2-4 一致；`ollama list` 三模型齐全。注意：7b 的 partial 文件是稀疏文件，看 du 才是真实进度；别因进度条数字就误判卡死、也别中途杀掉重拉。本次 7b 拉完未加载（QEMU 并行占内存），`ollama ps` 只见 0.5b。
- 聊天模型配置：`../jarvis-s2-2/config.yaml` 的 `providers.ollama-local.model` 为 `qwen2.5:0.5b`（J1 决定：聊天走 0.5b 快速档；7b 已拉齐备用，拆任务走 7b 尚未落地）。本次恢复时该行已是 0.5b，无需改动。
- 聊天服务：0.5b 就位后、7b 拉取前先起（聊天走 0.5b，不必等 7b；不动 Ollama 服务），setsid 形式（第 23 次的教训）。起服务那次 exec 报 output_drain_timeout，是已知情况（第 25 次的教训：server.py 子进程还在跑，不是起失败），/health 当即 ok=true，不用杀它；输出里又夹了一条 `python3: can't open file '/home/hatch/server.py'` 杂散报错（与上一轮同款），实际 server.py 进程在跑，/health 与 /chat 均通。验证：/health ok=true、router_mode=live、model_present=true（三模型在列）；/chat 实测"你好，请用一句话介绍你自己"→"我是来自阿里云的超大规模语言模型，我叫通义千问。"（model=ollama-local，tokens 35/18，latency 19.7s 含首次加载，$0；curl 超时设 180 秒，第一次一次通过，未触发 model_unavailable）；三模型齐后又验"你好"→"你好！很高兴能与你交流。有什么问题或需要帮助的吗？"（30/17 token，22.1s，$0；QEMU 并行抢 CPU，比空载慢）。`ollama ps` 见 qwen2.5:0.5b a8b0c5157701 在跑（486MB，100% CPU）。根盘剩 1.6G。

## 换机重起补充（2026-12-11 约 01:16 CST 换机，约 01:59 CST 恢复完成）

- 本次换机时间按本机 boot（2026-12-10 17:16 UTC）计。2026-12-10 23:11 验通的恢复（提交 0eba709）随本次换机清零，GitHub 上的提交未受影响。
- 老步骤一次走通：zstd 本次没装，开机无 apt 锁进程，按本地缓存办法 `dpkg-deb -x /var/cache/apt/archives/zstd_1.5.5+dfsg2-2ubuntu0.1_amd64.deb /tmp/zstd-pkg && cp /tmp/zstd-pkg/usr/bin/zstd /usr/bin/zstd` 取回 1.5.5，全程没走 apt；本地包 sha256 已验 1df9d622…，`zstd -dc` 流式解压到 /usr/local（解完核对 /usr/local/bin/ollama 位置），Ollama 0.40.17；useradd 按官方形式一次建对（`useradd -r -s /bin/false -U -m -d /usr/share/ollama ollama`，带 `-m -d`）；systemd 服务 + 代理 drop-in（取自 /etc/environment），服务第一次起就 active；0.5b 家目录拷回并 `chown -R ollama:ollama`（`cp -a ~/.ollama/models/. 目标/` 拷内容）。
- 这次 tar 包解出来的 `/usr/local/lib/ollama` 权限直接就是 755，ollama 用户跑 llama-server --version（0.9.0-dev）一次通过。教训不变：每次装完先看权限、先以 ollama 用户跑一次 llama-server --version 再往下走，别赌。
- 磁盘时序：开局根盘剩 7.4G，装完 Ollama 后剩 5.5G；拉模型前先清了 cuda_v12/v13 + vulkan（约 2.4G，清之前核过 /dev/nvidia* 与 /proc/driver/nvidia 均不存在），清后剩 7.3G 再拉。拉取期间未重启 ollama 服务。QEMU 同花顺模拟电脑并行运行未受影响，7b 只落盘未加载（聊天走 0.5b 快速档）。
- 模型：qwen2.5:0.5b a8b0c5157701（家目录拷回，380M）、qwen2.5:7b 845dbda0ea48（4.7GB，重拉，约 28 分钟，约 2.5 MB/s）、nomic-embed-text 0a109f422b47（274MB，重拉，约 2 分钟），digest 与 S2-4 基线一致；`ollama list` 三模型齐全。7b 的 partial 文件是稀疏文件，看 du 才是真实进度。
- 聊天服务：7b 拉取期间先起（0.5b 快速档，不动 Ollama 服务），setsid 形式；起服务 exec 报 output_drain_timeout 为已知现象，/health 当即 ok。验证：/health ok=true、model_present=true（三模型在列）；/chat 实测"你好，请用一句话介绍你自己"→"我是来自阿里云的超大规模语言模型，我叫通义千问。"（model=ollama-local，tokens 35/18，耗时 6.6s，$0），三模型齐后又验"你好"→正常回复（30/19 token，13.5s，$0）。根盘剩 1.5G。

## 换机重起补充（2026-12-11 约 02:38 CST 换机，约 03:11 CST 恢复完成）

- 本次换机时间按本机 boot（2026-12-10 18:38 UTC）计。01:59 验通的恢复（提交 ab9b371）随本次换机清零，GitHub 上的提交未受影响。
- 老步骤一次走通：本地包 sha256 已验 1df9d622…；zstd 本次没装，`dpkg-deb -x /var/cache/apt/archives/zstd_1.5.5+dfsg2-2ubuntu0.1_amd64.deb` 取回 1.5.5，全程没走 apt；`zstd -dc` 流式解压到 /usr/local，Ollama 0.40.17；useradd 按官方形式一次建对（uid 999，另加 video/render 组）；systemd 服务 + 代理 drop-in（取自 /etc/environment），服务第一次起就 active；0.5b 家目录拷内容（blobs+manifests）并 `chown -R ollama:ollama`，`ollama list` 当即见到。
- 这次 tar 包解出来的 `/usr/local/lib/ollama` 权限又是 770，起服务前 `chmod 755` 修掉，ollama 用户跑 llama-server --version（0.9.0-dev）一次通过。教训不变：每次装完先看权限、先以 ollama 用户跑一次 llama-server --version 再往下走，别赌。
- 磁盘时序：开局根盘剩 7.5G，装完 Ollama 后剩 5.5G；拉模型前先清 cuda_v12/v13 + vulkan（清之前核过 /dev/nvidia* 与 /proc/driver/nvidia 均不存在），清后剩 7.1G 再拉。拉取期间未重启 ollama 服务。QEMU 同花顺模拟电脑并行运行未受影响，7b 只落盘未加载（聊天走 0.5b 快速档）。
- 模型：qwen2.5:0.5b（家目录拷回，397MB，模型层 digest a8b0c5157701 与基线一致）、qwen2.5:7b 845dbda0ea48（4.7GB，重拉约 30 分钟）、nomic-embed-text 0a109f422b47（274MB，重拉），digest 与 S2-4 基线一致；`ollama list` 三模型齐全。7b 的 partial 文件是稀疏文件，看 du 才是真实进度。
- 聊天服务：0.5b 就位后、7b 拉取前先起（0.5b 快速档，配置未改），setsid 形式；起服务 exec 报 output_drain_timeout 为已知现象，/health 当即 ok。验证：/health ok=true、model_present=true（三模型在列）；/chat 实测"你好，请用一句话介绍你自己"→"我是来自阿里云的超大规模语言模型，我叫通义千问。"（model=ollama-local，tokens 35/18，耗时 12.2s，$0），三模型齐后又验"你好"→"你好！很高兴能与你交流。有什么问题或需要帮助的吗？"（30/17 token，12.1s，$0）。`ollama ps` 只见 0.5b（486MB，100% CPU），7b 未加载。根盘剩 1.6G。

## 换机重起补充（2026-12-11 约 07:04 CST 换机，约 07:49 CST 恢复完成）

- 本次换机时间按本机 boot（2026-12-10 23:04 UTC，machine-id 5997252fd1934e9a8e1220089b836be9）计。03:11 验通的恢复（提交 c79dbf4）随本次换机清零，GitHub 上的提交未受影响。恢复全程未再换机（收尾核对 machine-id 未变）。
- 老步骤一次走通：zstd 本次已装（/usr/bin/zstd），开机无 apt 锁进程，全程没走 apt；本地包 sha256 已验 1df9d622…，`zstd -dc` 流式解压到 /usr/local（解完核对 /usr/local/bin/ollama 位置），Ollama 0.40.17；useradd 按官方形式一次建对（`useradd -r -s /bin/false -U -m -d /usr/share/ollama ollama`，带 `-m -d`，uid 999，另加 video/render 组）；systemd 服务 + 代理 drop-in（取自 /etc/environment），服务第一次起就 active；0.5b 家目录拷回并 `chown -R ollama:ollama`（`cp -a /home/hatch/.ollama/models/. 目标/` 拷内容，models/models 嵌套坑没重现，`ollama list` 当即见到 0.5b）。
- 这次 tar 包解出来的 `/usr/local/lib/ollama` 权限直接就是 755，ollama 用户跑 llama-server --version（0.9.0-dev，build 1，commit 17701e48d）一次通过。教训不变：每次装完先看权限、先以 ollama 用户跑一次 llama-server --version 再往下走，别赌。
- 磁盘时序：开局根盘可用 6.6G；拉模型前先清 cuda_v12（1.3G）/cuda_v13（1.1G）+ vulkan（39M）（清之前核过 /dev/nvidia* 与 /proc/driver/nvidia 均不存在）。拉取期间未重启 ollama 服务。QEMU 同花顺模拟电脑并行运行未受影响，7b 只落盘未加载（聊天走 0.5b 快速档）。三模型拉完根盘剩 1.5G，全程未触发 ENOSPC。
- 模型：qwen2.5:0.5b a8b0c5157701（家目录拷回，397MB）、qwen2.5:7b 845dbda0ea48（4.7GB，重拉约 29 分钟：07:19 CST 起拉，07:29 检查点 1.6G、07:41 检查点 3.6G，约 2.7 MB/s）、nomic-embed-text 0a109f422b47（274MB，与 7b 并行拉，约 10 分钟），digest 与 S2-4 基线一致；`ollama list` 三模型齐全。7b 的 partial 文件是稀疏文件，看 du 才是真实进度。本次 7b 拉完未加载（QEMU 并行），`ollama ps` 只见 0.5b。
- 聊天服务：0.5b 就位后、7b 拉取期间先起（0.5b 快速档，`../jarvis-s2-2/config.yaml` 的 model 已是 qwen2.5:0.5b，配置未改），setsid 形式；起服务 exec 报 output_drain_timeout 为已知现象，输出里又夹了一条 `python3: can't open file '/home/hatch/server.py'` 杂散报错（与前几轮同款），实际 server.py 进程在跑，/health 当即 ok。验证：/health ok=true、router_mode=live、model_present=true（三模型在列）；/chat 实测"你好，请用一句话介绍你自己"→"我是来自阿里云的超大规模语言模型，我叫通义千问。"（model=ollama-local，tokens 35/18，耗时 8.2s，$0，第一次一次通过，未触发 model_unavailable），三模型齐后又验"你好"→"你好！很高兴能与你交流。如果你有任何问题或需要帮助，请随时告诉我。"（30/19 token，10.6s，$0）。`ollama ps` 见 qwen2.5:0.5b a8b0c5157701 在跑（486MB，100% CPU），7b 未加载。根盘剩 1.5G。

## 换机重起补充（2026-12-11 约 09:10 CST 换机，约 09:45 CST 恢复完成）

- 本次换机时间按本机 boot（2026-12-11 01:10 UTC，machine-id bf0971fb4d8c4967bb535f9ec80b6257）计。07:49 验通的恢复（提交 cac8f5e）随本次换机清零，GitHub 上的提交未受影响。恢复全程未再换机（收尾核对 machine-id 未变）。
- 老步骤一次走通：本地包 sha256 已验 1df9d622…；zstd 本次没装，`dpkg-deb -x /var/cache/apt/archives/zstd_1.5.5+dfsg2-2ubuntu0.1_amd64.deb` 取回 1.5.5，全程没走 apt；`zstd -dc` 流式解压到 /usr/local（解完核对 /usr/local/bin/ollama 位置），Ollama 0.40.17；useradd 按官方形式一次建对（uid 999，另加 video/render 组）；systemd 服务 + 代理 drop-in（取自 /etc/environment），服务第一次起就 active；0.5b 家目录拷回并 `chown -R ollama:ollama`（`cp -a /home/hatch/.ollama/models/. 目标/` 拷内容，models/models 嵌套坑没重现，`ollama list` 当即见到 0.5b）。
- 这次 tar 包解出来的 `/usr/local/lib/ollama` 权限又是 770，起服务前 `chmod 755` 修掉，ollama 用户跑 llama-server --version（0.9.0-dev，build 1，commit 17701e48d）一次通过。教训不变：每次装完先看权限、先以 ollama 用户跑一次 llama-server --version 再往下走，别赌。
- 磁盘时序：开局根盘剩 7.5G，装完 Ollama 后剩 5.2G；拉模型前先清 cuda_v12（1.3G）/cuda_v13（1.1G）+ vulkan（39M）（清之前核过 /dev/nvidia* 与 /proc/driver/nvidia 均不存在），清后剩 6.7G 再拉。拉取期间未重启 ollama 服务。QEMU 同花顺模拟电脑并行运行未受影响，7b 只落盘未加载（聊天走 0.5b 快速档）。三模型拉完根盘剩 1.5G，全程未触发 ENOSPC。
- 模型：qwen2.5:0.5b a8b0c5157701（家目录拷回，397MB）、qwen2.5:7b 845dbda0ea48（4.7GB，重拉约 31 分钟：09:20 CST 检查点 1.3G、09:29 检查点 3.0G、09:38 检查点 4.1G，约 2.4 MB/s）、nomic-embed-text 0a109f422b47（274MB，与 7b 并行拉，约 10 分钟），digest 与 S2-4 基线一致；`ollama list` 三模型齐全。7b 的 partial 文件是稀疏文件，看 du 才是真实进度。本次 7b 拉完未加载（QEMU 并行），`ollama ps` 只见 0.5b。
- 聊天服务：0.5b 就位后、7b 拉取期间先起（0.5b 快速档，`../jarvis-s2-2/config.yaml` 的 model 已是 qwen2.5:0.5b，配置未改），setsid 形式；起服务 exec 报 output_drain_timeout 为已知现象，/health 当即 ok。验证：/health ok=true、router_mode=live、model_present=true（三模型在列）；/chat 实测"你好，请用一句话介绍你自己"→"你好，我是阿里云开发的超大规模语言模型，我叫通义千问。"（model=ollama-local，tokens 35/20，耗时 21.3s 含首次加载，$0，第一次一次通过，未触发 model_unavailable），三模型齐后又验"你好"→"你好！很高兴能与你交流。有什么我可以帮助你的吗？"（30/15 token，7.4s，$0）。`ollama ps` 见 qwen2.5:0.5b a8b0c5157701 在跑（486MB，100% CPU），7b 未加载。根盘剩 1.5G。
