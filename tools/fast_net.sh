#!/bin/bash
# GitHub 的云端电脑在境外，到 Gitee 的线路丢包多，默认的传输算法只有十几 KB/s；
# 换成 BBR 后实测约 900 KB/s。只在 GitHub 的 Linux 云端电脑上用，失败也不影响后面的步骤。
sudo modprobe tcp_bbr || true
sudo sysctl -w net.core.default_qdisc=fq net.ipv4.tcp_congestion_control=bbr || true
sudo sysctl -w net.core.wmem_max=67108864 net.ipv4.tcp_wmem="4096 1048576 67108864" || true
