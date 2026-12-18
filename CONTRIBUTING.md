# 参与开发

当前版本供内部研究复核。新增自有或第三方资产时请同时更新来源、修改说明与授权材料。

## 在一个新目录验证

```sh
python -m pip install -e '.[assets,test]'
python -m pytest -q
python scripts/assets.py verify
python scripts/experiment.py all --output runs/review
python scripts/experiment.py all --check-only --output runs/review
python scripts/solo.py verify
python scripts/octet.py check
```

- 新乐器请说明质量、长度、角度、时间单位和受力接口，提供单独加载与撤去激励对照。
- 机器人改动要说明采用的 URDF、主体尺度、碰撞模型和惯量。几何复核与重新求解动力学分开标记。
- 新实验参考 [string](tasks/string/) 和 [impact](tasks/impact/)。给出独立验收程序，并加入至少一种足以令它失败的反例。
- 改进音色时同时保留原始浮点波形、测音失败和退步样本，分开报告开发曲目与留出曲目。
- 请勿提交下载凭证、私有路径、编译缓存、大模型、未获授权的商用录音及曲谱。

[工程导览](docs/architecture.md) · [数据使用说明](NOTICE.md)
