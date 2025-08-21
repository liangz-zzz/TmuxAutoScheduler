#!/bin/bash

# 拷贝 crontab 配置文件
cp /auto_trigger/scripts/auto_trigger_control.txt /etc/cron.d/auto-trigger-cron

# 设置权限
chmod 0644 /etc/cron.d/auto-trigger-cron

# 载入 crontab
crontab /etc/cron.d/auto-trigger-cron

touch /var/log/cron.log

# 启动 cron 服务（用 service 命令启动）
service cron start

# 输出 cron 日志，保持容器运行
tail -f /var/log/cron.log
