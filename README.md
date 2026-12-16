# GeoVision 🛰️

**Land-use classification of EuroSAT satellite images: a CNN built from scratch vs. transfer learning (ResNet50, MobileNetV2) in PyTorch.**

> 🇬🇧 English summary below · 🇹🇷 Türkçe proje dokümantasyonu aşağıda.

![Example images from the 10 EuroSAT classes](report/outputs/figures/class_examples.png)

## English summary

**Question:** Do ImageNet-pretrained models (MobileNetV2, ResNet50) beat our own CNN trained from scratch (GeoVisionNet), and does the gap grow when only 10% of the training data is available?

- **Data:** EuroSAT RGB, 27,000 images (64×64), 10 land-use classes, stratified 70/15/15 split.
- **Model A, GeoVisionNet:** 4-block CNN (~1.2M parameters) designed step by step with an ablation study and grid search.
- **Model B, transfer learning:** MobileNetV2 and ResNet50 in three setups: feature extraction (B1), partial fine-tuning (B2) and full fine-tuning (B3).
- **Evaluation:** macro-F1 on a held-out test set, mean ± std over 3 seeds; all choices made on validation only.

| Training data | GeoVisionNet (from scratch) | Best transfer model (ResNet50, full fine-tuning) |
|---|---|---|
| 100% | 0.9776 ± 0.0019 | **0.9873 ± 0.0029** |
| 10%  | 0.8670 ± 0.0033 | **0.9705 ± 0.0018** |

**Takeaway:** with the full data our small CNN comes within one point of ResNet50, but with only 10% of the data transfer learning wins by about 10 points.

![Test macro-F1 of all models](report/outputs/figures/final_test_macro_f1.png)

**Tech:** Python · PyTorch · torchvision · scikit-learn · pandas · Google Colab (T4 GPU)

**Team:** Mohamed Ashraf Mohamed Sayed · Moustafa Mohamed Hamdy Mohamed (FET312 Deep Learning course, Istanbul Topkapı University)

---

## GeoVision · FET312 Derin Öğrenme Final Projesi

**Uydu görüntülerinde arazi kullanımı sınıflandırması: sıfırdan CNN (GeoVisionNet) ve aktarım öğrenmesi (MobileNetV2 / ResNet50; B1 öznitelik çıkarma, B2 kısmi ve B3 tam ince ayar)**

| | |
|---|---|
| Ekip | Mohamed Ashraf Mohamed Sayed (22040301236) · Moustafa Mohamed Hamdy Mohamed (22040301194) |
| Ders | FET312 Derin Öğrenme · Dr. Yıldız Karadayı |
| Veri | EuroSAT RGB, 27.000 görüntü, 64×64, 10 sınıf |
| Görev | Sınıflandırma · ana metrik makro-F1 |

**Araştırma sorusu:** EuroSAT üzerinde, ImageNet ağırlıklarıyla başlatılıp ince ayar yapılan MobileNetV2/ResNet50,
sıfırdan eğitilen özgün CNN modelimiz GeoVisionNet'ten test kümesinde daha yüksek makro-F1 elde eder mi ve bu fark
eğitim verisinin %10'u kullanıldığında daha mı büyüktür?

---

## Final raporu

- 📄 **Rapor (PDF):** [`report/MohamedSayed_22040301236_MoustafaMohamed_22040301194_GeoVision_FET312_Rapor.pdf`](report/MohamedSayed_22040301236_MoustafaMohamed_22040301194_GeoVision_FET312_Rapor.pdf)
- 📝 **Rapor (Word):** [`report/MohamedSayed_22040301236_MoustafaMohamed_22040301194_GeoVision_FET312_Rapor.docx`](report/MohamedSayed_22040301236_MoustafaMohamed_22040301194_GeoVision_FET312_Rapor.docx)
- Rapordaki tüm sonuç tabloları ve şekiller: [`report/outputs/results/`](report/outputs/results/) ve [`report/outputs/figures/`](report/outputs/figures/)

**Özet sonuç (test, makro-F1, 3 tohum ortalaması ± SS):** tam veride GeoVisionNet (A) 0.9776 ± 0.0019, en iyi B modeli (ResNet50, B3 tam ince ayar) 0.9873 ± 0.0029; eğitim verisinin %10'unda A 0.8670 ± 0.0033, en iyi B (ResNet50 B3) 0.9705 ± 0.0018.

---

## Depo yapısı

```
GeoVision/
├── README.md
├── requirements.txt
├── geovision.py          # ortak modül: veri hattı, modeller, eğitim döngüsü, metrikler, şekiller
├── notebooks/
│   ├── MohamedSayed_22040301236_MoustafaMohamed_22040301194_GeoVision_FET312_1.ipynb   # veri, bölünme, temel modeller
│   ├── MohamedSayed_22040301236_MoustafaMohamed_22040301194_GeoVision_FET312_2.ipynb   # A modeli: GeoVisionNet + ayar
│   ├── MohamedSayed_22040301236_MoustafaMohamed_22040301194_GeoVision_FET312_3.ipynb   # B modelleri: MobileNetV2, ResNet50
│   └── MohamedSayed_22040301236_MoustafaMohamed_22040301194_GeoVision_FET312_4.ipynb   # test değerlendirmesi + hata analizi
├── report/
│   ├── MohamedSayed_22040301236_MoustafaMohamed_22040301194_GeoVision_FET312_Rapor.pdf    # final raporu
│   ├── MohamedSayed_22040301236_MoustafaMohamed_22040301194_GeoVision_FET312_Rapor.docx   # final raporu (Word)
│   ├── build_report.py   # raporu şablondan ve sonuçlardan üreten betik
│   ├── texts.json        # rapor metinleri
│   └── outputs/          # rapordaki sonuçların ve şekillerin kopyası
└── outputs/              # not defterleri tarafından üretilir
    ├── splits/           # eurosat_split_seed42.json (bölünme indeksleri), train_norm_stats.json
    ├── results/          # ayar tabloları, doğrulama ve test sonuçları (csv/json)
    ├── figures/          # rapordaki tüm şekiller
    └── runs/             # model kontrol noktaları (depoya eklenmez, Drive'da saklanır)
```

| Not defteri | İçerik | Sorumlu | GPU | Yaklaşık süre (T4) |
|---|---|---|---|---|
| `_1` | Veri indirme, sınıf dağılımı, katmanlı %70/%15/%15 bölünme + %10 alt küme, normalleştirme istatistikleri, çoğunluk sınıfı ve renk histogramı + LR | Mohamed | gerekmez | ~3 dk |
| `_2` | GeoVisionNet mimarisi, tek-batch testi, adım adım tasarım (A0→A4 ablation), iki aşamalı ızgara araması (11 çalıştırma), 3 tohum × {tam, %10} | Mohamed | gerekir | ~50–70 dk |
| `_3` | MobileNetV2 ve ResNet50, aynı başlangıçtan üç senaryo: **B1** öznitelik çıkarma, **B2** kısmi ince ayar, **B3** tam ince ayar; B2/B3 lr ayarı (8 çalıştırma), 2 mimari × 3 senaryo × 3 tohum × {tam, %10} | Moustafa | gerekir | ~3–5 saat |
| `_4` | Test kümesinde tek seferlik değerlendirme, tek karşılaştırma tablosu (temel, A, B1, B2, B3; ortalama ± SS, en iyi ★), aktarım öğrenmesi yanıtı, en iyi A ve en iyi B için karışıklık matrisleri ve hata örnekleri | Moustafa | önerilir | ~10 dk |

## Çalıştırma (Google Colab)

1. **Depoyu Google Drive'a koyun.** Drive'da `MyDrive/GeoVision` klasörü bu deponun içeriğini içermelidir
   (en azından `geovision.py`). İki yol:
   - Colab'da bir hücrede: `!git clone https://github.com/mohamed-ashraf31/GeoVision.git /content/drive/MyDrive/GeoVision`
     (önce Drive'ı bağlayın), **veya**
   - depoyu zip olarak indirip `MyDrive/GeoVision` klasörüne yükleyin.

   Klasör bulunamazsa not defterleri depoyu otomatik olarak `/content/GeoVision`'a klonlar
   (kurulum hücresindeki `REPO_URL`); çıktılar yine Drive'daki `MyDrive/GeoVision/outputs` klasörüne yazılır.
2. Not defterlerini **sırayla** açın: `_1` → `_2` → `_3` → `_4`.
3. `_2`, `_3`, `_4` için *Çalışma zamanı → Çalışma zamanı türünü değiştir → T4 GPU* seçin.
4. *Çalışma zamanı → Tümünü çalıştır*. İlk hücre Drive erişimi ister.

**Kesintiye dayanıklılık:** Her çalıştırma `outputs/runs/<ad>/` altına `best.pt`, `last.pt` ve `summary.json` kaydeder.
Colab oturumu koparsa not defterini yeniden çalıştırmanız yeterlidir: bitmiş çalıştırmalar atlanır, yarım kalan
çalıştırma kaldığı epoch'tan devam eder.

**Hızlı deneme:** Kodu birkaç dakikada uçtan uca denemek için kurulum hücresinde `QUICK = True` yapın
(küçük alt kümeler, 2 epoch, çıktılar `outputs/runs_quick/` altına). Rapordaki sonuçlar `QUICK = False` ile üretilir.

## Veri seti

- **EuroSAT (RGB)** — P. Helber vd. [1]. Kaynak: https://github.com/phelber/eurosat · MIT lisansı.
- `torchvision.datasets.EuroSAT(root, download=True)` ile otomatik indirilir (~90 MB); veri depoya eklenmez.
- Resmî test kümesi olmadığı için **katmanlı %70 / %15 / %15** bölünme sabit tohumla (42) oluşturulur ve
  `outputs/splits/eurosat_split_seed42.json` dosyasına **indeksler ve dosya yollarıyla** kaydedilir.
  Temel modeller, A ve B **aynı** bölünmeyi kullanır. Ek deney: eğitim kümesinin katmanlı %10'u (1.890 görüntü).

## Deney ayarları

| | Temel modeller | A: GeoVisionNet | B: MobileNetV2 / ResNet50 |
|---|---|---|---|
| Başlatma | — | rastgele (Kaiming) | ImageNet-1K (`IMAGENET1K_V2`, torchvision) |
| Girdi | 64×64 | 64×64, eğitim kümesi ortalama/std | 128×128 (bilineer), ImageNet ortalama/std |
| Veri artırma | — | yatay/dikey çevirme, 90° döndürme (yalnızca eğitim) | aynı |
| Mimari | çoğunluk sınıfı; 96 boyutlu renk histogramı + LR | 4 × [Conv3×3–BN–ReLU ×2 + MaxPool], 32-64-128-256, GAP, Dropout, Linear(10); ~1,2 M param. | gövde + yeni başlık (GAP + Dropout 0,2 + Linear(10)) |
| Eğitim | LR: `C` doğrulamayla seçilir | AdamW, CE, batch 128, kosinüs lr, AMP; A0→A4 adım adım tasarım | **B1:** gövde donuk, yalnızca başlık, lr 1e-3, ≤10 epoch · **B2:** B1'den, son bloklar çözülür (ResNet50 `layer4`; MobileNetV2 son 4 ters artık blok + son 1×1 evrişim), ≤20 epoch · **B3:** B1'den, tüm katmanlar, ≤20 epoch |
| Bütçe | — | ≤30 epoch, erken durdurma (val makro-F1, sabır 5) | her senaryo toplam ≤30 epoch (B1 dahil), aynı erken durdurma |
| Ayar (ızgara, yalnızca doğrulama) | `C` ∈ {0,01; 0,1; 1; 10} (4 deneme) | lr ∈ {3e-4, 1e-3, 3e-3} × wd ∈ {1e-4, 1e-2}; blok ∈ {3, 4, 5} × dropout ∈ {0,3; 0,5} (11 deneme) | B2 lr ∈ {1e-4, 3e-4}, B3 lr ∈ {1e-5, 1e-4} (mimari başına 4 deneme) |
| Tohumlar | deterministik | 42, 43, 44 | 42, 43, 44 |

- B2 ve B3 **aynı B1 kontrol noktasından** başlar (önce başlık eğitilir, sonra ince ayar yapılır).
- Tüm seçimler (en iyi A varyantı ve en iyi B senaryosu dahil) **yalnızca doğrulama makro-F1'ine** göre yapılır. Test kümesi yalnızca `_4` not defterinde,
  bir kez kullanılır; tahminler `outputs/results/test_predictions_v2.npz`'ye kaydedilir ve yeniden hesaplanmaz.
- Normalleştirme istatistikleri ve LR'nin `StandardScaler`'ı yalnızca eğitim kümesinden öğrenilir.
- Ön eğitim verisi (ImageNet-1K, doğal fotoğraflar) EuroSAT'ın Sentinel-2 karelerini içermez; test örneklerimiz ön eğitimde görülmemiştir.
- Değerlendirmede `model.eval()` ve `torch.no_grad()` kullanılır; dondurulmuş BatchNorm katmanları eğitimde de `eval` modunda tutulur.
- Metrikler: makro-F1 (ana), doğruluk, sınıf bazında duyarlılık, karışıklık matrisi.

## Sonuçların yeniden üretilmesi

Yukarıdaki dört not defteri sırayla çalıştırıldığında rapordaki tüm tablolar ve şekiller `outputs/` altında üretilir:

| Rapordaki öğe | Dosya |
|---|---|
| Karşılaştırma tablosu (temel, A, B1, B2, B3; ortalama ± SS, en iyi ★) | `outputs/results/final_test_results.csv` / `.md` |
| Araştırma sorusu (B − A farkı ve SS) | `outputs/results/research_question_gaps.csv` |
| A için adım adım tasarım (ablation) | `outputs/results/modelA_ablation.csv`, `outputs/figures/modelA_ablation_curves.png` |
| A için ayar tablosu | `outputs/results/modelA_tuning.csv`, `outputs/figures/modelA_tuning.png` |
| B senaryoları: parametreler / dondurulan katmanlar / ayar | `outputs/results/modelB_scenario_params.csv`, `modelB_frozen_layers.csv`, `modelB_tuning.csv`, `modelB_val_summary.csv` |
| Öğrenme eğrileri (A ve her B senaryosu) | `outputs/figures/learning_curves_A_vs_B_*.png`, `modelA_learning_curves_*.png`, `modelB_*_scenarios_*.png`, `modelB_*_B{1,2,3}_learning_curves_full.png` |
| Karışıklık matrisleri | `outputs/figures/test_confusion_full.png`, `test_confusion_10pct.png` |
| Hata örnekleri | `outputs/figures/errors_*.png` |
| Sınıf bazında duyarlılık | `outputs/results/final_per_class_recall.csv` |

## Kaynakça

[1] P. Helber, B. Bischke, A. Dengel ve D. Borth, "EuroSAT: A novel dataset and deep learning benchmark for land use and land cover classification," *IEEE J. Sel. Topics Appl. Earth Observ. Remote Sens.*, c. 12, s. 7, ss. 2217–2226, 2019.
[2] K. He, X. Zhang, S. Ren ve J. Sun, "Deep residual learning for image recognition," in *Proc. IEEE CVPR*, 2016, ss. 770–778.
[3] M. Sandler, A. Howard, M. Zhu, A. Zhmoginov ve L.-C. Chen, "MobileNetV2: Inverted residuals and linear bottlenecks," in *Proc. IEEE CVPR*, 2018, ss. 4510–4520.
[4] A. Paszke vd., "PyTorch: An imperative style, high-performance deep learning library," in *Proc. NeurIPS*, 2019, ss. 8024–8035.
