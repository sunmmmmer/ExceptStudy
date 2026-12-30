# ExceptStudy


研究 CPython 八个标准库包中宽泛捕获和仅含 pass 的分支有多少重合。所有程序仅用 Python 标准库。原始实验环境为 Windows、CPython 3.12.14、SQLite 3.53.1。支持 Python 3.11 及以上版本，需包含 sqlite3 和标准库 .py 源文件。不同发行版的文件、换行或版本差异可能改变哈希与统计。

## 快速复现

打开终端，切换到本目录。Windows 也可把 python 换成 py -3.12。

~~~sh
python -m unittest -v
python study.py --out rerun
python verify.py --out rerun
python dashboard.py rerun
~~~

用浏览器打开 rerun/index.html。直接看本次结果可打开 results/index.html。默认输出目录为 results，重跑会刷新同名文件，请使用新的 --out 保留原样本。要核对归档与本机安装是否一致，用 python verify.py --out results。校验会对比文件集合、SHA-256、except 行号和 CSV。结果有差异时先对比 files.csv，再检查版本。

## 分析自己的包

~~~sh
python study.py --root ./src --packages mypkg anotherpkg --out demo
python verify.py --root ./src --out demo
python dashboard.py demo
~~~

包名须为根目录的直接子目录名，递归读取 .py。只分析可信的本地工程。程序不导入目标模块。读取或解析失败记入 files.csv 的 error，扫描退出码为 1，汇总排除失败文件。未找到文件则回滚数据库并报错。打开 CSV 时请按纯文本导入。

## 结果与实现

- study.py 中 Scanner 记录各处理分支，Raises 查找当前分支内的 raise，qwerty 管理 SQLite。results/qwerty.sqlite 可用 SQLite 客户端查询。
- files.csv 为文件清单，handlers.csv 每行对应一个 except 或 except*。line 和 end_line 从 1 开始，scope 为词法作用域，star 标记 except*，caught 为重建表达式，raise_lines 为包含的 raise 行号。
- kind 的 bare、base、exception 计作 broad。动态表达式 dynamic 和其他形式 other 单列。pass_only 表示直接语句全为 pass。has_raise 只表示语法存在。summary.csv 的 broad_pass 与 broad_raise 分别为交集，broad_pct 为百分数。
- results/run.json、tests.txt、check.txt 记录环境和验证输出。被分析的 CPython 源码由本机提供，仓库不分发目标源码。

~~~sql
SELECT path,line,scope,caught FROM handlers
WHERE broad=1 AND pass_only=1 ORDER BY path,line;
~~~
