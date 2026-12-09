#!/bin/bash
cd "$(dirname "$0")" || exit 1
printf '独立链路探测服务，关闭请按 Control+C。\n'
printf '手机与 Mac 连同一局域网，在 App 第 4 区填写适用地址：\n'
for interface in en0 en1 en2; do
  probe_address=$(/usr/sbin/ipconfig getifaddr "$interface" 2>/dev/null)
  if [ -n "$probe_address" ]; then printf '  %s: http://%s:8877\n' "$interface" "$probe_address"; fi
done
printf '本服务只接收随机探测数据，不运行模型，不保存上传内容。\n'
printf '仅用于可信局域网实验；监听所有本机网络接口，与翻译服务 8765 独立。\n'
.venv/bin/python -m uvicorn lab.probe_server:app --host 0.0.0.0 --port 8877
read -r -p '服务已结束，按回车关闭…'
