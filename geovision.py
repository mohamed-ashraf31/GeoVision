"""
geovision.py · GeoVision (FET312 Derin Öğrenme Final Projesi) ortak yardımcı modülü

Tüm not defterleri (1-4) bu dosyayı içe aktarır; böylece veri hattı, modeller,
eğitim döngüsü ve metrikler her modelde AYNI koddan gelir (adil karşılaştırma).

İçerik
------
1. Yeniden üretilebilirlik  : set_seed, get_device
2. Veri                     : load_eurosat, load_split, load_norm_stats, load_images_uint8, color_histogram
3. GPU veri hattı           : BatchIterator, Preprocessor (artırma + yeniden boyutlandırma + normalleştirme)
4. Modeller                 : GeoVisionNet (A, sıfırdan), TransferNet (B, MobileNetV2 / ResNet50)
5. Eğitim                   : train_model (AMP, AdamW, erken durdurma, Drive'a kontrol noktası, devam etme),
                              run_experiment (tamamlanan çalıştırmaları atlar),
                              run_transfer_scenario (B1 öznitelik çıkarma / B2 kısmi / B3 tam ince ayar)
6. Değerlendirme            : predict, compute_metrics, aggregate_runs
7. Şekiller                 : plot_history, plot_confusion, show_misclassified

Ekip: Mohamed Ashraf Mohamed Sayed (22040301236) · Moustafa Mohamed Hamdy Mohamed (22040301194)
"""
from __future__ import annotations

import copy
import json
import math
import os
import random
import time
from typing import Callable, Dict, List, Optional, Sequence

import numpy as np
import torch
import torch.nn as nn
import torch.nn.functional as F
from sklearn.metrics import accuracy_score, confusion_matrix, f1_score, recall_score

CLASS_NAMES = ["AnnualCrop", "Forest", "HerbaceousVegetation", "Highway", "Industrial",
               "Pasture", "PermanentCrop", "Residential", "River", "SeaLake"]
NUM_CLASSES = len(CLASS_NAMES)

# torchvision ImageNet ağırlıklarının beklediği normalleştirme
IMAGENET_MEAN = [0.485, 0.456, 0.406]
IMAGENET_STD = [0.229, 0.224, 0.225]


# =====================================================================================
# 1. Yeniden üretilebilirlik
# =====================================================================================
def set_seed(seed: int, deterministic: bool = False) -> None:
    """Python, NumPy ve PyTorch (CPU + GPU) rastgele üreteçlerini sabitler.

    deterministic=True cuDNN'i deterministik moda alır (daha yavaş). Varsayılan olarak
    cudnn.benchmark açık bırakılır: tohum sabitken sonuçlar çok küçük farklarla tekrarlanır;
    bu yüzden zaten her yapılandırma 3 tohumla eğitilip ortalama ± SS raporlanır.
    """
    random.seed(seed)
    np.random.seed(seed)
    torch.manual_seed(seed)
    torch.cuda.manual_seed_all(seed)
    torch.backends.cudnn.deterministic = deterministic
    torch.backends.cudnn.benchmark = not deterministic


def get_device() -> torch.device:
    return torch.device("cuda" if torch.cuda.is_available() else "cpu")


# =====================================================================================
# 2. Veri
# =====================================================================================
def load_eurosat(data_root: str = "./data"):
    """torchvision.datasets.EuroSAT'ı (RGB, 27.000 görüntü) dönüşümsüz yükler / indirir."""
    from torchvision import datasets
    ds = datasets.EuroSAT(root=data_root, download=True)
    assert list(ds.classes) == CLASS_NAMES, f"Beklenmeyen sınıf sırası: {ds.classes}"
    return ds


def _relative_paths(dataset, data_root: str) -> List[str]:
    img_dir = os.path.join(data_root, "eurosat", "2750")
    return [os.path.relpath(p, img_dir).replace(os.sep, "/") for p, _ in dataset.samples]


def load_split(path: str, dataset=None, data_root: str = "./data") -> Dict[str, np.ndarray]:
    """Not Defteri 1'de kaydedilen bölünmeyi yükler.

    dataset verilirse, yerel dosya sırasının kaydedilen sırayla aynı olduğu kontrol edilir;
    farklıysa indeksler dosya yolları üzerinden yeniden eşleştirilir (aynı görüntüler aynı kümede kalır).
    """
    with open(path) as f:
        sp = json.load(f)
    out = {k: np.asarray(sp[k], dtype=np.int64) for k in ["train", "val", "test", "train_10pct"]}
    if dataset is not None:
        local = _relative_paths(dataset, data_root)
        if local != sp["files"]:
            print("Uyarı: dosya sırası farklı, bölünme dosya yollarıyla yeniden eşleştiriliyor.")
            pos = {p: i for i, p in enumerate(local)}
            out = {k: np.sort(np.array([pos[sp["files"][i]] for i in v])) for k, v in out.items()}
    # Güvenlik kontrolleri: kümeler ayrık, %10 alt küme eğitimin içinde
    tr, va, te = set(out["train"]), set(out["val"]), set(out["test"])
    assert tr.isdisjoint(va) and tr.isdisjoint(te) and va.isdisjoint(te), "Kümeler kesişiyor!"
    assert set(out["train_10pct"]) <= tr, "%10 alt küme eğitim kümesinin dışında!"
    return out


def load_norm_stats(path: str):
    """Yalnızca eğitim kümesinden hesaplanmış kanal ortalaması ve std'si (Not Defteri 1)."""
    with open(path) as f:
        st = json.load(f)
    return list(st["mean"]), list(st["std"])


def load_images_uint8(dataset, cache_path: Optional[str] = None) -> torch.Tensor:
    """Tüm görüntüleri (N, 3, 64, 64) uint8 tensörüne yükler (~330 MB).

    Görüntüleri bir kez belleğe almak, Colab'ın 2 çekirdekli CPU'sunda PIL tabanlı
    DataLoader darboğazını ortadan kaldırır; artırma ve normalleştirme GPU'da yapılır.
    """
    if cache_path and os.path.exists(cache_path):
        return torch.from_numpy(np.load(cache_path))
    arr = np.stack([np.asarray(dataset[i][0].convert("RGB"), dtype=np.uint8) for i in range(len(dataset))])
    arr = np.ascontiguousarray(arr.transpose(0, 3, 1, 2))  # (N, H, W, C) -> (N, C, H, W)
    if cache_path:
        os.makedirs(os.path.dirname(cache_path) or ".", exist_ok=True)
        np.save(cache_path, arr)
    return torch.from_numpy(arr)


def color_histogram(imgs_nhwc: np.ndarray, n_bins: int = 32, chunk: int = 2000) -> np.ndarray:
    """Temel model öznitelikleri: (N, H, W, 3) uint8 -> (N, 3*n_bins) normalleştirilmiş renk histogramı."""
    if len(imgs_nhwc) > chunk:
        return np.concatenate([color_histogram(imgs_nhwc[i:i + chunk], n_bins, chunk)
                               for i in range(0, len(imgs_nhwc), chunk)])
    n, h, w, _ = imgs_nhwc.shape
    bins = (imgs_nhwc.astype(np.int32) * n_bins) // 256
    feats = np.zeros((n, 3 * n_bins), dtype=np.float32)
    for c in range(3):
        flat = bins[..., c].reshape(n, -1) + np.arange(n)[:, None] * n_bins
        feats[:, c * n_bins:(c + 1) * n_bins] = np.bincount(
            flat.ravel(), minlength=n * n_bins).reshape(n, n_bins) / (h * w)
    return feats


# =====================================================================================
# 3. GPU veri hattı
# =====================================================================================
class BatchIterator:
    """Bellekteki uint8 görüntülerden mini-batch üretir.

    X: (N, 3, H, W) uint8 tensör (CPU veya GPU), y: (N,) etiket, indices: kullanılacak örnekler.
    shuffle=True ise her epoch'ta sabit tohumlu bir üreteçle karıştırılır.
    """

    def __init__(self, X: torch.Tensor, y: torch.Tensor, indices, batch_size: int,
                 shuffle: bool, device: torch.device, seed: int = 0):
        self.X, self.y = X, y
        self.indices = torch.as_tensor(np.asarray(indices), dtype=torch.long)
        self.batch_size, self.shuffle, self.device = batch_size, shuffle, device
        self.gen = torch.Generator().manual_seed(seed)

    def __len__(self):
        return math.ceil(len(self.indices) / self.batch_size)

    def __iter__(self):
        idx = self.indices[torch.randperm(len(self.indices), generator=self.gen)] if self.shuffle else self.indices
        for s in range(0, len(idx), self.batch_size):
            b = idx[s:s + self.batch_size]
            xb = self.X[b.to(self.X.device)].to(self.device, non_blocking=True)
            yb = self.y[b.to(self.y.device)].to(self.device, non_blocking=True)
            yield xb, yb


class Preprocessor:
    """uint8 batch -> normalleştirilmiş float batch (GPU'da).

    augment=True (yalnızca eğitim): rastgele yatay çevirme, dikey çevirme ve k·90° döndürme.
    Uydu görüntülerinde "yukarı" yönü anlamsız olduğundan bu dönüşümler etiketi değiştirmez.
    size: B modelleri için 64 -> 128 bilineer büyütme (None = 64 olarak kalır).
    mean/std: A modeli için eğitim istatistikleri, B modelleri için ImageNet istatistikleri.
    """

    def __init__(self, mean, std, size: Optional[int] = None, augment: bool = False):
        self.mean = torch.tensor(mean, dtype=torch.float32).view(1, 3, 1, 1)
        self.std = torch.tensor(std, dtype=torch.float32).view(1, 3, 1, 1)
        self.size, self.augment = size, augment

    @staticmethod
    def random_dihedral(x: torch.Tensor) -> torch.Tensor:
        """Her örneğe bağımsız olarak rastgele yatay/dikey çevirme ve 90° döndürme uygular."""
        n = x.shape[0]
        dev = x.device
        hflip = torch.rand(n, device=dev) < 0.5
        vflip = torch.rand(n, device=dev) < 0.5
        x = torch.where(hflip.view(-1, 1, 1, 1), x.flip(3), x)
        x = torch.where(vflip.view(-1, 1, 1, 1), x.flip(2), x)
        k = torch.randint(0, 4, (n,), device=dev)
        out = x.clone()
        for r in (1, 2, 3):
            m = k == r
            if m.any():
                out[m] = torch.rot90(x[m], r, dims=(2, 3))
        return out

    def __call__(self, xb: torch.Tensor, train: bool = False) -> torch.Tensor:
        x = xb.float().div_(255.0)
        if train and self.augment:
            x = self.random_dihedral(x)
        if self.size is not None and self.size != x.shape[-1]:
            x = F.interpolate(x, size=(self.size, self.size), mode="bilinear", align_corners=False)
        x = (x - self.mean.to(x.device)) / self.std.to(x.device)
        return x.contiguous(memory_format=torch.channels_last)


# =====================================================================================
# 4. Modeller
# =====================================================================================
class ConvBlock(nn.Sequential):
    """[Conv3x3 - BatchNorm - ReLU] x 2 + MaxPool(2).  bn=False: BatchNorm yok, evrişimlerde bias var
    (yalnızca Not Defteri 2'deki adım adım tasarım / ablation deneyinin ilk varyantları için)."""

    def __init__(self, c_in: int, c_out: int, bn: bool = True):
        def conv_bn_relu(ci, co):
            if bn:
                return [nn.Conv2d(ci, co, 3, padding=1, bias=False), nn.BatchNorm2d(co), nn.ReLU(inplace=True)]
            return [nn.Conv2d(ci, co, 3, padding=1, bias=True), nn.ReLU(inplace=True)]
        super().__init__(*conv_bn_relu(c_in, c_out), *conv_bn_relu(c_out, c_out), nn.MaxPool2d(2))


class GeoVisionNet(nn.Module):
    """A modeli: ekibimizin tasarladığı, rastgele ağırlıklarla başlatılan CNN.

    n_blocks evrişim bloğu, kanal sayıları base_ch * 2^i (varsayılan 32-64-128-256),
    ardından Global Average Pooling, Dropout ve 10 çıkışlı doğrusal katman.
    Varsayılan yapılandırma ≈ 1,2 M parametre.
    """

    def __init__(self, n_blocks: int = 4, base_ch: int = 32, dropout: float = 0.5,
                 num_classes: int = NUM_CLASSES, bn: bool = True):
        super().__init__()
        chans = [base_ch * 2 ** i for i in range(n_blocks)]
        blocks, c_in = [], 3
        for c in chans:
            blocks.append(ConvBlock(c_in, c, bn=bn))
            c_in = c
        self.features = nn.Sequential(*blocks)
        self.pool = nn.AdaptiveAvgPool2d(1)
        self.dropout = nn.Dropout(dropout)
        self.classifier = nn.Linear(c_in, num_classes)
        self._init_weights()

    def _init_weights(self):
        for m in self.modules():
            if isinstance(m, nn.Conv2d):
                nn.init.kaiming_normal_(m.weight, mode="fan_out", nonlinearity="relu")
                if m.bias is not None: nn.init.zeros_(m.bias)
            elif isinstance(m, nn.BatchNorm2d):
                nn.init.ones_(m.weight); nn.init.zeros_(m.bias)
            elif isinstance(m, nn.Linear):
                nn.init.normal_(m.weight, 0, 0.01); nn.init.zeros_(m.bias)

    def forward(self, x):
        x = self.pool(self.features(x)).flatten(1)
        return self.classifier(self.dropout(x))


class TransferNet(nn.Module):
    """B modeli: ImageNet-1K ön eğitimli gövde + kendi tasarladığımız yeni başlık.

    Başlık: Global Average Pooling + Dropout + Linear(10).
    Senaryolar (aynı ön eğitimli başlangıç noktasından):
    B1 (stage=1) öznitelik çıkarma : gövdenin tamamı dondurulur, yalnızca yeni başlık eğitilir.
    B2 (stage=2) kısmi ince ayar   : B1'den başlanır; gövdenin son blokları çözülür:
        - ResNet50     : layer4
        - MobileNetV2  : features[14:18] = son 4 ters artık (inverted residual) blok
                         + features[18] (son 1x1 evrişim, 320 -> 1280 kanal)
    B3 (stage=3) tam ince ayar     : B1'den başlanır; tüm katmanlar eğitilebilir.
    Dondurulmuş katmanlardaki BatchNorm'lar eğitim sırasında da eval modunda tutulur
    (çalışan ortalama/varyans ImageNet değerlerinde sabit kalır).
    """

    def __init__(self, arch: str = "mobilenet_v2", dropout: float = 0.2,
                 num_classes: int = NUM_CLASSES, pretrained: bool = True):
        super().__init__()
        from torchvision import models
        self.arch = arch
        if os.environ.get("GEOVISION_OFFLINE_TEST") == "1":  # yalnızca internetsiz kod testi için
            pretrained = False
        if arch == "mobilenet_v2":
            w = models.MobileNet_V2_Weights.IMAGENET1K_V2 if pretrained else None
            net = models.mobilenet_v2(weights=w)
            self.backbone = net.features                        # 19 alt modül (0..18)
            feat_dim = 1280
            self.finetune_modules = [f"backbone.{i}" for i in range(14, 19)]
        elif arch == "resnet50":
            w = models.ResNet50_Weights.IMAGENET1K_V2 if pretrained else None
            net = models.resnet50(weights=w)
            self.backbone = nn.Sequential(
                *[getattr(net, n) for n in ["conv1", "bn1", "relu", "maxpool", "layer1", "layer2", "layer3", "layer4"]])
            feat_dim = 2048
            self.finetune_modules = ["backbone.7"]             # layer4
        else:
            raise ValueError(f"Bilinmeyen mimari: {arch}")
        self.weights_name = str(w) if pretrained else "random"
        self.pool = nn.AdaptiveAvgPool2d(1)
        self.dropout = nn.Dropout(dropout)
        self.classifier = nn.Linear(feat_dim, num_classes)
        nn.init.normal_(self.classifier.weight, 0, 0.01); nn.init.zeros_(self.classifier.bias)
        self.set_stage(1)

    def forward(self, x):
        x = self.pool(self.backbone(x)).flatten(1)
        return self.classifier(self.dropout(x))

    def set_stage(self, stage: int) -> None:
        self.stage = stage
        assert stage in (1, 2, 3), stage
        for p in self.backbone.parameters():
            p.requires_grad = stage == 3
        if stage == 2:
            mods = dict(self.named_modules())
            for name in self.finetune_modules:
                for p in mods[name].parameters():
                    p.requires_grad = True
        for p in self.classifier.parameters():
            p.requires_grad = True

    def train(self, mode: bool = True):
        super().train(mode)
        if mode:  # dondurulmuş BatchNorm katmanları istatistik güncellemesin
            for m in self.backbone.modules():
                if isinstance(m, nn.modules.batchnorm._BatchNorm) and not any(
                        p.requires_grad for p in m.parameters()):
                    m.eval()
        return self

    def layer_status(self):
        """Raporda kullanılmak üzere gövdenin üst düzey bloklarının dondurulma durumu."""
        rows = []
        for name, mod in self.backbone.named_children():
            n = sum(p.numel() for p in mod.parameters())
            tr = sum(p.numel() for p in mod.parameters() if p.requires_grad)
            rows.append({"blok": f"backbone.{name} ({type(mod).__name__})", "parametre": n,
                         "durum": "parametresiz" if n == 0 else "ince ayar" if tr > 0 else "donduruldu"})
        n = sum(p.numel() for p in self.classifier.parameters())
        rows.append({"blok": "başlık (GAP + Dropout + Linear)", "parametre": n, "durum": "eğitiliyor"})
        return rows

    def frozen_summary(self) -> str:
        """Karşılaştırma tablosu için kısa açıklama: kaç üst düzey gövde bloğunun dondurulduğu."""
        st = [r for r in self.layer_status() if r["blok"].startswith("backbone.") and r["durum"] != "parametresiz"]
        fr = [r for r in st if r["durum"] == "donduruldu"]
        if not fr:
            return "yok (tüm katmanlar eğitilir)"
        if len(fr) == len(st):
            return f"tüm gövde ({len(st)}/{len(st)} blok)"
        first_tr = next(r["blok"].split(" ")[0] for r in st if r["durum"] != "donduruldu")
        return f"{len(fr)}/{len(st)} blok (çözülen: {first_tr}…sonu)"


def count_params(model: nn.Module):
    total = sum(p.numel() for p in model.parameters())
    trainable = sum(p.numel() for p in model.parameters() if p.requires_grad)
    return total, trainable


# =====================================================================================
# 5. Değerlendirme yardımcıları (eğitimde de kullanılır)
# =====================================================================================
def compute_metrics(y_true, y_pred, class_names: Sequence[str] = CLASS_NAMES) -> Dict:
    y_true, y_pred = np.asarray(y_true), np.asarray(y_pred)
    rec = recall_score(y_true, y_pred, average=None, labels=range(len(class_names)), zero_division=0)
    return {
        "accuracy": float(accuracy_score(y_true, y_pred)),
        "macro_f1": float(f1_score(y_true, y_pred, average="macro", zero_division=0)),
        "per_class_recall": {c: round(float(r), 4) for c, r in zip(class_names, rec)},
    }


@torch.no_grad()
def predict(model: nn.Module, X: torch.Tensor, y: torch.Tensor, indices, pre: Preprocessor,
            device: torch.device, batch_size: int = 512, amp: bool = True):
    """model.eval() + torch.no_grad() ile tahmin. Dönüş: (y_true, y_pred, olasılıklar, ortalama kayıp)."""
    model.eval()
    it = BatchIterator(X, y, indices, batch_size, shuffle=False, device=device)
    ys, ps, probs, loss_sum, n = [], [], [], 0.0, 0
    use_amp = amp and device.type == "cuda"
    for xb, yb in it:
        with torch.autocast(device_type=device.type, dtype=torch.float16, enabled=use_amp):
            logits = model(pre(xb, train=False))
        logits = logits.float()
        loss_sum += F.cross_entropy(logits, yb, reduction="sum").item(); n += len(yb)
        p = logits.softmax(1)
        ys.append(yb.cpu()); ps.append(p.argmax(1).cpu()); probs.append(p.cpu())
    return (torch.cat(ys).numpy(), torch.cat(ps).numpy(), torch.cat(probs).numpy(), loss_sum / max(n, 1))


# =====================================================================================
# 6. Eğitim
# =====================================================================================
def _save_json(obj, path):
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w") as f:
        json.dump(obj, f, indent=2, ensure_ascii=False)
    os.replace(tmp, path)


def train_model(model: nn.Module, X: torch.Tensor, y: torch.Tensor, train_idx, val_idx,
                pre: Preprocessor, device: torch.device, lr: float = 1e-3, weight_decay: float = 1e-4,
                max_epochs: int = 30, patience: int = 5, batch_size: int = 128, seed: int = 42,
                amp: bool = True, scheduler: str = "cosine", ckpt_dir: Optional[str] = None,
                tag: str = "", verbose: bool = True, history: Optional[List[Dict]] = None,
                epoch_offset: int = 0) -> Dict:
    """Bir modeli eğitir; doğrulama makro-F1'ine göre erken durdurma (sabır = patience).

    - Kayıp: çapraz entropi; optimizasyon: AdamW (yalnızca requires_grad=True parametreler).
    - scheduler="cosine": öğrenme oranı max_epochs boyunca kosinüs ile azalır; "none": sabit.
    - AMP (float16 karma hassasiyet) yalnızca GPU'da açılır.
    - ckpt_dir verilirse her epoch sonunda `last.pt` (devam etmek için) ve en iyi epoch'ta
      `best.pt` kaydedilir. Colab bağlantısı koparsa aynı çağrı kaldığı epoch'tan devam eder.
    Dönüş: {"history": [...], "best_epoch", "best_val_macro_f1", "epochs_run", "train_time_s"}
    En iyi ağırlıklar modele geri yüklenir.
    """
    model.to(device).to(memory_format=torch.channels_last)
    params = [p for p in model.parameters() if p.requires_grad]
    opt = torch.optim.AdamW(params, lr=lr, weight_decay=weight_decay)
    sched = (torch.optim.lr_scheduler.CosineAnnealingLR(opt, T_max=max_epochs)
             if scheduler == "cosine" else None)
    use_amp = amp and device.type == "cuda"
    scaler = torch.amp.GradScaler("cuda", enabled=use_amp)

    if ckpt_dir:
        os.makedirs(ckpt_dir, exist_ok=True)
    hist = list(history or [])
    start_ep, best_f1, best_ep, bad, best_state, elapsed = 0, -1.0, -1, 0, None, 0.0
    last_path = os.path.join(ckpt_dir, f"last{tag}.pt") if ckpt_dir else None
    best_path = os.path.join(ckpt_dir, f"best{tag}.pt") if ckpt_dir else None
    if last_path and os.path.exists(last_path):  # yarıda kalan çalıştırmaya devam et
        ck = torch.load(last_path, map_location=device, weights_only=False)
        model.load_state_dict(ck["model"]); opt.load_state_dict(ck["opt"])
        if sched and ck.get("sched"): sched.load_state_dict(ck["sched"])
        scaler.load_state_dict(ck["scaler"])
        start_ep, best_f1, best_ep, bad = ck["epoch"] + 1, ck["best_f1"], ck["best_ep"], ck["bad"]
        hist, elapsed = ck["history"], ck.get("elapsed", 0.0)
        best_state = torch.load(best_path, map_location="cpu", weights_only=False) if os.path.exists(best_path) else None
        torch.set_rng_state(ck["torch_rng"].cpu())  # map_location GPU'ya taşır; RNG durumu CPU tensörü olmalı
        if verbose: print(f"  ↻ {last_path} bulundu, epoch {start_ep + 1}'den devam ediliyor.")
        if bad >= patience:
            start_ep = max_epochs  # erken durdurma zaten tetiklenmişti

    it = BatchIterator(X, y, train_idx, batch_size, shuffle=True, device=device, seed=seed + start_ep)
    for ep in range(start_ep, max_epochs):
        t0 = time.time()
        model.train()
        loss_sum, correct, n = 0.0, 0, 0
        for xb, yb in it:
            xb = pre(xb, train=True)
            with torch.autocast(device_type=device.type, dtype=torch.float16, enabled=use_amp):
                logits = model(xb)
                loss = F.cross_entropy(logits, yb)
            opt.zero_grad(set_to_none=True)
            scaler.scale(loss).backward()
            scaler.step(opt); scaler.update()
            loss_sum += loss.item() * len(yb); n += len(yb)
            correct += (logits.argmax(1) == yb).sum().item()
        if sched: sched.step()
        yt, yp, _, val_loss = predict(model, X, y, val_idx, pre, device, amp=amp)
        m = compute_metrics(yt, yp)
        dt = time.time() - t0; elapsed += dt
        row = {"epoch": epoch_offset + ep + 1, "train_loss": loss_sum / n, "train_acc": correct / n,
               "val_loss": val_loss, "val_acc": m["accuracy"], "val_macro_f1": m["macro_f1"],
               "lr": opt.param_groups[0]["lr"], "time_s": round(dt, 1)}
        hist.append(row)
        improved = m["macro_f1"] > best_f1
        if improved:
            best_f1, best_ep, bad = m["macro_f1"], epoch_offset + ep + 1, 0
            best_state = copy.deepcopy({k: v.detach().cpu() for k, v in model.state_dict().items()})
            if best_path: torch.save(best_state, best_path)
        else:
            bad += 1
        if verbose:
            print(f"  ep {row['epoch']:2d} | train loss {row['train_loss']:.4f} acc {row['train_acc']:.4f} | "
                  f"val loss {val_loss:.4f} acc {m['accuracy']:.4f} F1 {m['macro_f1']:.4f}"
                  f"{' *' if improved else ''} | {dt:.1f}s")
        if last_path:
            torch.save({"model": model.state_dict(), "opt": opt.state_dict(),
                        "sched": sched.state_dict() if sched else None, "scaler": scaler.state_dict(),
                        "epoch": ep, "best_f1": best_f1, "best_ep": best_ep, "bad": bad,
                        "history": hist, "elapsed": elapsed, "torch_rng": torch.get_rng_state()}, last_path)
        if bad >= patience:
            if verbose: print(f"  Erken durdurma: {patience} epoch boyunca doğrulama makro-F1 iyileşmedi.")
            break
    if best_state is not None:
        model.load_state_dict(best_state)
    return {"history": hist, "best_epoch": best_ep, "best_val_macro_f1": best_f1,
            "epochs_run": len(hist), "train_time_s": round(elapsed, 1)}


def run_experiment(name: str, build_fn: Callable[[], nn.Module], X, y, train_idx, val_idx,
                   pre: Preprocessor, device, runs_dir: str, seed: int = 42, **train_kwargs) -> Dict:
    """A modeli (tek aşamalı) için bir çalıştırma. runs_dir/name/summary.json varsa yeniden eğitmez.

    Kaydedilenler: best.pt (en iyi ağırlıklar), last.pt (devam için), summary.json (geçmiş + özet).
    """
    out = os.path.join(runs_dir, name)
    summ_path = os.path.join(out, "summary.json")
    if os.path.exists(summ_path):
        with open(summ_path) as f:
            s = json.load(f)
        print(f"✓ {name}: önceden tamamlanmış (val makro-F1 = {s['best_val_macro_f1']:.4f}), atlanıyor.")
        return s
    os.makedirs(out, exist_ok=True)
    print(f"▶ {name}")
    set_seed(seed)
    model = build_fn()
    total, trainable = count_params(model)
    res = train_model(model, X, y, train_idx, val_idx, pre, device, seed=seed, ckpt_dir=out, **train_kwargs)
    res.update({"name": name, "seed": seed, "params_total": total, "params_trainable": trainable,
                "n_train": int(len(train_idx)),
                "config": {k: v for k, v in train_kwargs.items() if isinstance(v, (int, float, str, bool))}})
    _save_json(res, summ_path)
    print(f"  → en iyi epoch {res['best_epoch']}, val makro-F1 = {res['best_val_macro_f1']:.4f}, "
          f"süre {res['train_time_s'] / 60:.1f} dk")
    return res


SCENARIO_LABEL = {1: "B1 öznitelik çıkarma", 2: "B2 kısmi ince ayar", 3: "B3 tam ince ayar"}


def b_run_name(scenario: int, arch: str, data: str, seed: int, lr: float) -> str:
    """B çalıştırmalarının ortak adı (Not Defteri 3 ve 4 aynı adı kullanır).
    Öğrenme oranı adda yer aldığı için ayar çalıştırması (tohum 42, tam veri) son çalıştırma olarak yeniden kullanılır."""
    return f"B{scenario}_{arch}_{data}_seed{seed}_lr{lr:g}"


def run_transfer_scenario(name: str, arch: str, scenario: int, X, y, train_idx, val_idx, pre: Preprocessor,
                          device, runs_dir: str, seed: int = 42, dropout: float = 0.2,
                          init_from: Optional[str] = None, lr: float = 1e-3, weight_decay: float = 1e-4,
                          max_epochs: int = 10, **common) -> Dict:
    """B modeli için tek bir aktarım öğrenmesi senaryosu.

    scenario=1 (B1): ImageNet ağırlıklarından başlanır, gövde donuk, yalnızca yeni başlık eğitilir.
    scenario=2 (B2) / 3 (B3): `init_from` = aynı tohumun B1 çalıştırma klasörü. B1'in en iyi ağırlıkları
        (eğitilmiş başlık dahil) yüklenir; B2'de son bloklar, B3'te tüm katmanlar çözülür. Böylece B2 ve B3
        AYNI başlangıç noktasından başlar ve rastgele başlığın büyük gradyanları ön eğitimli ağırlıkları bozmaz.
    Geçmiş (history) B1 epoch'larının ardından numaralanır; `total_epochs` ve `total_time_s` B1'i de içerir.
    runs_dir/name/summary.json varsa yeniden eğitilmez.
    """
    out = os.path.join(runs_dir, name)
    summ_path = os.path.join(out, "summary.json")
    if os.path.exists(summ_path):
        with open(summ_path) as f:
            s = json.load(f)
        print(f"✓ {name}: önceden tamamlanmış (val makro-F1 = {s['best_val_macro_f1']:.4f}), atlanıyor.")
        return s
    os.makedirs(out, exist_ok=True)
    print(f"▶ {name}  [{arch} · {SCENARIO_LABEL[scenario]} · lr {lr:g}]")
    set_seed(seed + 1000 * (scenario - 1))
    model = TransferNet(arch, dropout=dropout)
    prev = {"epochs_run": 0, "train_time_s": 0.0, "best_val_macro_f1": None}
    if scenario > 1:
        assert init_from, "B2/B3 için B1 çalıştırması (init_from) gerekli"
        with open(os.path.join(init_from, "summary.json")) as f:
            prev = json.load(f)
        model.load_state_dict(torch.load(os.path.join(init_from, "best.pt"), map_location="cpu",
                                         weights_only=False))
    model.set_stage(scenario)
    tot, tr = count_params(model)
    print(f"  eğitilebilir parametre {tr:,} / {tot:,} · dondurulan: {model.frozen_summary()}")
    r = train_model(model, X, y, train_idx, val_idx, pre, device, lr=lr, weight_decay=weight_decay,
                    max_epochs=max_epochs, seed=seed + 1000 * (scenario - 1), ckpt_dir=out,
                    epoch_offset=prev["epochs_run"], **common)
    for h in r["history"]:
        h["stage"] = scenario
    r.update({"name": name, "arch": arch, "scenario": scenario, "scenario_label": SCENARIO_LABEL[scenario],
              "weights": model.weights_name, "seed": seed, "lr": lr, "weight_decay": weight_decay,
              "max_epochs": max_epochs, "dropout": dropout, "init_from": os.path.basename(init_from or ""),
              "b1_epochs": prev["epochs_run"], "b1_val_macro_f1": prev["best_val_macro_f1"],
              "total_epochs": prev["epochs_run"] + r["epochs_run"],
              "total_time_s": round(prev["train_time_s"] + r["train_time_s"], 1),
              "params_total": tot, "params_trainable": tr, "frozen": model.frozen_summary(),
              "finetuned_blocks": (model.finetune_modules if scenario == 2 else
                                   ["tümü"] if scenario == 3 else []),
              "n_train": int(len(train_idx))})
    _save_json(r, summ_path)
    print(f"  → en iyi epoch {r['best_epoch']}, val makro-F1 = {r['best_val_macro_f1']:.4f}, "
          f"süre {r['train_time_s'] / 60:.1f} dk")
    return r


def aggregate_runs(values: Sequence[float]) -> str:
    """Tohumlar arası ortalama ± standart sapma (örneklem SS, ddof=1)."""
    v = np.asarray(values, dtype=float)
    sd = v.std(ddof=1) if len(v) > 1 else 0.0
    return f"{v.mean():.4f} ± {sd:.4f}"


# =====================================================================================
# 7. Şekiller
# =====================================================================================
def plot_history(histories: Dict[str, List[Dict]], title: str = "", save_path: Optional[str] = None):
    """Epoch başına eğitim/doğrulama kaybı ve doğrulama makro-F1'i (öğrenme eğrileri)."""
    import matplotlib.pyplot as plt
    fig, axes = plt.subplots(1, 2, figsize=(13, 4.2))
    for i, (label, h) in enumerate(histories.items()):
        c = f"C{i}"
        ep = [r["epoch"] for r in h]
        axes[0].plot(ep, [r["train_loss"] for r in h], "--", color=c, label=f"{label} · eğitim")
        axes[0].plot(ep, [r["val_loss"] for r in h], "-", color=c, label=f"{label} · doğrulama")
        axes[1].plot(ep, [r["val_macro_f1"] for r in h], "-", color=c, label=label)
        best = max(h, key=lambda r: r["val_macro_f1"])
        axes[1].scatter([best["epoch"]], [best["val_macro_f1"]], color=c, marker="*", s=120, zorder=3)
        for prev_r, r in zip(h, h[1:]):   # senaryo/aşama değişimi (örn. B1 → B2/B3) noktalı çizgiyle
            if r.get("stage") != prev_r.get("stage"):
                for ax in axes: ax.axvline(r["epoch"] - 0.5, color=c, ls=":", lw=1)
    axes[0].set(xlabel="epoch", ylabel="çapraz entropi kaybı", title="Kayıp")
    axes[1].set(xlabel="epoch", ylabel="makro-F1", title="Doğrulama makro-F1 (★ = seçilen epoch)")
    from matplotlib.ticker import MaxNLocator
    for ax in axes:
        ax.grid(alpha=.3); ax.legend(fontsize=8); ax.xaxis.set_major_locator(MaxNLocator(integer=True))
    if title: fig.suptitle(title)
    fig.tight_layout()
    if save_path: fig.savefig(save_path, dpi=150, bbox_inches="tight")
    plt.show()


def plot_confusion(y_true, y_pred, title: str = "", save_path: Optional[str] = None, ax=None):
    import matplotlib.pyplot as plt
    from sklearn.metrics import ConfusionMatrixDisplay
    cm = confusion_matrix(y_true, y_pred, labels=range(NUM_CLASSES), normalize="true")
    own = ax is None
    if own: fig, ax = plt.subplots(figsize=(8, 7))
    ConfusionMatrixDisplay(cm, display_labels=CLASS_NAMES).plot(ax=ax, cmap="Blues", values_format=".2f",
                                                                colorbar=False)
    ax.set_title(title)
    plt.setp(ax.get_xticklabels(), rotation=45, ha="right")
    if own:
        plt.tight_layout()
        if save_path: plt.savefig(save_path, dpi=150, bbox_inches="tight")
        plt.show()
    return cm


def top_confusions(y_true, y_pred, k: int = 8):
    cm = confusion_matrix(y_true, y_pred, labels=range(NUM_CLASSES))
    off = cm.astype(float).copy(); np.fill_diagonal(off, 0)
    order = np.argsort(off.ravel())[::-1][:k]
    rows = []
    for o in order:
        t, p = np.unravel_index(o, off.shape)
        if off[t, p] == 0:
            break
        rows.append({"gerçek": CLASS_NAMES[t], "tahmin": CLASS_NAMES[p], "adet": int(off[t, p]),
                     "gerçek sınıfın %'si": round(float(100 * off[t, p] / cm[t].sum()), 1)})
    return rows


def show_misclassified(X_uint8: torch.Tensor, indices, y_true, y_pred, probs, true_cls: int, pred_cls: int,
                       n: int = 8, title: str = "", save_path: Optional[str] = None):
    """Gerçek sınıfı true_cls olup pred_cls olarak tahmin edilen örnekleri, en emin olunan hatadan başlayarak gösterir."""
    import matplotlib.pyplot as plt
    indices = np.asarray(indices)
    m = np.where((y_true == true_cls) & (y_pred == pred_cls))[0]
    if len(m) == 0:
        print(f"{CLASS_NAMES[true_cls]} → {CLASS_NAMES[pred_cls]}: hata yok.")
        return
    m = m[np.argsort(-probs[m, pred_cls])][:n]
    fig, axes = plt.subplots(1, len(m), figsize=(2.1 * len(m), 2.6), squeeze=False)
    for ax, j in zip(axes[0], m):
        ax.imshow(X_uint8[indices[j]].permute(1, 2, 0).numpy())
        ax.set_title(f"#{indices[j]}\np={probs[j, pred_cls]:.2f}", fontsize=8); ax.axis("off")
    fig.suptitle(title or f"Gerçek: {CLASS_NAMES[true_cls]} → Tahmin: {CLASS_NAMES[pred_cls]} "
                          f"({len(np.where((y_true == true_cls) & (y_pred == pred_cls))[0])} hata)", fontsize=10)
    fig.tight_layout()
    if save_path: fig.savefig(save_path, dpi=150, bbox_inches="tight")
    plt.show()
