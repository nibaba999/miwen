"""觅文命令行入口（Windows 安装包里的 miwen-cli.exe）。用法见 agent.py。"""
import sys

import agent

if __name__ == "__main__":
    sys.exit(agent.main())
