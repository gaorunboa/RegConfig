@echo off
echo --65001--UTF-8
echo me="%~dpnx0"
echo cd=%cd%
CD /D "%~dp0"
echo cd=%cd%
echo --060--
set "myBatchName=%~n0"  
echo 001.The name of this batch file is: %myBatchName%
title %myBatchName%
 
echo python %myBatchName%
python %myBatchName%

:END
IF ?%1==? timeout 30


