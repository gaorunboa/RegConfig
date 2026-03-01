@echo off
echo 开始部署字幕程序到远程Win10电脑...

REM 设置远程电脑信息
set REMOTE_IP=192.168.10.62
set REMOTE_USER=Administrator
set REMOTE_PASS=Am147258369
set REMOTE_PATH=C:\subtitle_app
REM ansible_user=Administrator
REM ansible_password=Am147258369

REM 创建远程目录
echo 创建远程目录...
net use \\192.168.10.62\C$ Am147258369 /user:Administrator
mkdir \\192.168.10.62\C$\subtitle_app 2>nul

S:
CD /D S:\i\aa\ok\gix\a\RegConfig\RegConfig\src

REM 复制程序文件
echo 复制程序文件...
copy host_b_subtitle.py \\192.168.10.62\C$\subtitle_app\
copy config_manager.py \\192.168.10.62\C$\subtitle_app\
copy utils.py \\192.168.10.62\C$\subtitle_app\

REM 创建安装脚本
echo 创建安装脚本...
(
echo @echo off
echo cd /d C:\subtitle_app
echo echo 安装Python依赖...
echo pip install opencv-python redis numpy psycopg2-binary
echo echo 安装完成！
echo echo 运行程序：python host_b_subtitle.py
echo pause
) > \\192.168.10.62\C$\subtitle_app\install.bat

TYPE \\192.168.10.62\C$\subtitle_app\install.bat

REM 远程执行安装
echo 远程执行安装...
psexec \\192.168.10.62 -u Administrator -p Am147258369 cmd /c "C:\subtitle_app\install.bat"

echo 部署完成！
pause
