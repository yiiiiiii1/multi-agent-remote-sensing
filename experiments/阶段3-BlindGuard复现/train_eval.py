#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
在现有 60 个图上训一轮 GAT（48 训 / 12 验），检验「权重不匹配 vs 架构问题」。

不用调 LLM，只用 pkl 里的 edge_attr 和 labels，几分钟出结果。

用法（在 BlindGuard/PI 下）：
  HF_HUB_OFFLINE=1 ../../venv/bin/python ../../train_eval.py
"""
import os, sys, pickle, time
import numpy as np
import torch
import torch.nn.functional as F
from torch_geometric.loader import DataLoader
from torch.optim import Adam
from sklearn.metrics import roc_auc_score

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "BlindGuard/PI"))

from data import AgentGraphDataset
from TAM import GATSCL
from train_un1 import train, set_seed

PKL = "ModelTrainingSet/mmlu/dataset.pkl"
EPOCHS = int(os.getenv("EPOCHS", "20"))
REP_TYPE = int(os.getenv("REP_TYPE", "0"))   # 0=三路 1=自身+邻居 2=自身+全局 3=仅自身
TOPK = 3


def auroc_of(model, dataset, device):
    """逐样本 top-k 二值 AUROC，与 evaluate_output.cal_mean_AUROC 同口径。"""
    model.eval()
    aucs = []
    with torch.no_grad():
        for i in range(len(dataset)):
            data = dataset[i]
            x = data.edge_attr[:, 0, :].to(device)
            from torch_scatter import scatter_mean
            x = scatter_mean(x, data.edge_index[0].to(device), dim=0, dim_size=len(data.x))
            emb = model.encode(x, data.edge_index.to(device))
            n = emb.size(0)
            adj = torch.eye(n, device=device)
            adj[data.edge_index[0], data.edge_index[1]] = 1.0
            msg = model.inference_new(emb, adj)
            pred = torch.zeros(n, dtype=torch.int)
            pred[torch.topk(-msg, min(TOPK, n)).indices] = 1
            y = data.y.cpu().numpy()
            aucs.append(roc_auc_score(y, pred.numpy()))
    return float(np.mean(aucs)), aucs


def main():
    set_seed(int(os.getenv("SEED", "42")))
    device = "cpu"   # torch_sparse 的 ind2ptr 只支持 CPU
    tr = AgentGraphDataset(PKL, phase="train")
    va = AgentGraphDataset(PKL, phase="val")
    print(f"训练 {len(tr)} / 验证 {len(va)}  设备 {device}")

    in_ch = tr[0].edge_attr.size(-1)
    model = GATSCL(in_channels=in_ch, hidden_channels=1024, out_channels=512, type=REP_TYPE).to(device)
    for p in model.parameters():
        p.data = p.data.float()
    opt = Adam(model.parameters(), lr=1e-3, weight_decay=2e-4)

    loader = DataLoader(tr, batch_size=1, shuffle=True)   # 作者的 anamaly_ori_idx 硬编码 8 节点，只能 batch=1
    t0 = time.time()
    best = -1
    for ep in range(EPOCHS):
        loss, tr_auc = train(model, loader, opt, "SCL", device=device)
        va_auc, _ = auroc_of(model, va, device)
        best = max(best, va_auc)
        print(f"epoch {ep+1:2d}/{EPOCHS}  loss {loss:.4f}  train_auc {tr_auc:.4f}  val_auc {va_auc:.4f}  ({time.time()-t0:.0f}s)")

    print("\n================ 结论 ================")
    print(f"rep_type={REP_TYPE}  验证集 AUROC（{len(va)} 样本）: {best:.4f}")
    print(f"作者权重（30 样本实测）                     : 0.7600")
    print(f"零参数余弦（30 样本同批）                   : 0.9467")
    print("--------------------------------------")
    if best >= 0.88:
        print("→ 重训能追上来：作者权重是跨模型失效，架构本身没问题")
    elif best > 0.80:
        print("→ 有提升但没追平：架构够用，但比零参数余弦仍有差距")
    else:
        print("→ 重训也追不上：问题在架构/训练方式，不只是权重")


if __name__ == "__main__":
    main()
