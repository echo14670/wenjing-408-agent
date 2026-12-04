# 问径 408 Windows 试用包

1. 完整解压 ZIP，准备 64 位 Python 3.11 或 3.12。启动器会先尝试 `py`，找不到相应版本时会检查 PATH 中的 `python`。
2. 双击 `start-wenjing.cmd`。首次启动会联网安装后端依赖。看到服务启动后，打开 <http://127.0.0.1:4184/>。
3. 小测和题库检索可以直接试用。使用 AI 答疑前，在工作台的「模型配置」连接本机 Ollama、LM Studio 或已有的 OpenAI 兼容服务。

关闭启动窗口即可停止本机服务。默认端口占用时，可在包目录运行 `start-wenjing.cmd --port 4185`，然后打开对应端口。

`VERSION.json` 记录此包的 Git 提交、题数和运行题库 SHA-256。题目来源见 [来源台账](docs/resource-sources.md)。
