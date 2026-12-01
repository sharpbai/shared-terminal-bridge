# SSH 中退格异常与 tmux 终端定义

## 现象与原因

2026-11-23 在 aws-tokyo-vpn1 会话、Debian 10 主机 jp-tokyo-sci-vpn-0001 上，输入 abc、按 Backspace、再输入 x 后，画面成为 abc x。Vim 也提示 tmux-256color 不存在，回退到 ansi。临时设置 TERM=screen-256color 后，操作者确认退格恢复。

tmux 内使用 TERM=tmux-256color，SSH 将终端类型带到远端。远端应用依赖本机 terminfo 查找光标移动、擦除和重绘序列。缺少对应定义时，行编辑显示可能异常。

## 定位

在出问题的远端 Shell 中检查：

```sh
printenv TERM
stty -a
bind -p | grep backward-delete-char
infocmp tmux-256color
```

bind 是 Bash 的内建命令。当前案例中 erase 为 ^?，Bash 的 C-h 和 C-? 均绑定 backward-delete-char。Ctrl+V 后按 Backspace 显示 ^?，证明收到 DEL。infocmp 报找不到终端定义，结合切换 TERM 后恢复，定位到 terminfo 缺失。

## 安装与恢复

先核对目标主机和权限，再使用该发行版的包管理器安装终端定义。Debian 10 本次需要 ncurses-term：

```sh
hostname
cat /etc/os-release
apt-get install -y --no-install-recommends ncurses-term
infocmp tmux-256color >/dev/null
```

临时恢复可在当前 SSH Shell 使用：

```sh
export TERM=screen-256color
```

确认 tmux-256color 定义可读后，恢复当前 Shell：

```sh
export TERM=tmux-256color
infocmp tmux-256color >/dev/null && printenv TERM
```

在空白输入行测试 abc → Backspace → x，应显示 abx。重新 SSH 连接也会重新传递本地 tmux 的终端类型。

## Debian 10 归档源的本次处理

本次普通安装命中了旧 security.debian.org 地址并返回 404。最终从 Debian 官方安全归档下载同版本包，使用本机 APT 元数据中的 SHA-256 核对后安装：

```sh
pkg=/tmp/ncurses-term_6.1-deb10u5_all.deb
version=6.1+20181013-2+deb10u5
expected=$(apt-cache show ncurses-term=$version | sed -n 's/^SHA256: //p')
test -n "$expected" &&
curl -fL --connect-timeout 15 --max-time 90   https://archive.debian.org/debian-security/pool/updates/main/n/ncurses/ncurses-term_6.1+20181013-2+deb10u5_all.deb   -o "$pkg" &&
printf '%s  %s\n' "$expected" "$pkg" | sha256sum -c - &&
dpkg -i "$pkg"
```

实测安装版本为 6.1+20181013-2+deb10u5。安装后 infocmp 检查成功，当前 Shell 已恢复 TERM=tmux-256color。恢复后的人工退格测试尚待确认。归档命令只适用于此版本和对应元数据，其他系统按实际包版本处理。

## 哪些环境需要检查

旧版或精简 Debian/Ubuntu 云镜像、裁剪过的容器及嵌入式系统，可能缺少扩展 terminfo。包归属随发行版和版本变化，以 infocmp tmux-256color 的实际结果判断。较新的 Debian trixie 已将该定义包含在 ncurses-base 中。

参考 [tmux FAQ](https://github.com/tmux/tmux/wiki/FAQ)、[Debian trixie ncurses-base 文件清单](https://packages.debian.org/trixie/all/ncurses-base/filelist)。

相关入口为[托管会话管理](managed-sessions.md)。
