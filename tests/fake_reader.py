"""测试用的读取子进程：文件名带“卡死”就一直不返回，带“崩溃”就直接退出，其他照常读。"""
import os
import time

import extractors


def child_main(conn, level):
    real = extractors.extract

    def fake(path, settings):
        name = os.path.basename(path)
        if "卡死" in name:
            time.sleep(600)
        if "崩溃" in name:
            os._exit(3)
        return real(path, settings)
    extractors.extract = fake
    import readproc
    readproc.child_main(conn, level)
