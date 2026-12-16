# -*- coding: utf-8 -*-
"""GeoVision FET312 final raporu: resmi Word şablonundan .docx üretir.

Kullanım: python3 build_report.py <sablon.docx> <outputs_klasoru_veya_yok> <cikti.docx>
outputs klasörü (results/, figures/) yoksa sayılar ve şekiller sarı yer tutucu olarak kalır.
"""
import copy, csv, json, os, sys
import docx
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_COLOR_INDEX
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Pt, RGBColor, Inches

TEMPLATE, OUT, DEST = sys.argv[1], sys.argv[2], sys.argv[3]
RES = os.path.join(OUT, "results")
FIG = os.path.join(OUT, "figures")
TXT = json.load(open(sys.argv[4])) if len(sys.argv) > 4 else {}   # sonuçlara bağlı yorum metinleri

INK = RGBColor(0x1B, 0x1A, 0x3A)
CAP = RGBColor(0x44, 0x46, 0x5A)


def have(name):
    return os.path.exists(os.path.join(RES, name))


def read_csv(name):
    if not have(name):
        return None
    with open(os.path.join(RES, name), encoding="utf-8") as f:
        return list(csv.DictReader(f))


def read_json(name):
    return json.load(open(os.path.join(RES, name))) if have(name) else None


# ------------------------------------------------------------------ belge ve yardımcılar
d = docx.Document(TEMPLATE)
body = d.element.body
els = list(body.iterchildren())
cover_title, cover_sub, cover_tbl, team_tbl = els[1], els[2], els[3], els[5]
# kapaktan sonrasını sil (sectPr kalır)
for el in els[6:]:
    if el.tag != qn("w:sectPr"):
        body.remove(el)


def tpl_text(p_el, text, color=INK):
    p = docx.text.paragraph.Paragraph(p_el, d)
    runs = p.runs
    runs[0].text = text
    runs[0].font.color.rgb = color
    for r in runs[1:]:
        r._r.getparent().remove(r._r)


def add_runs(p, text):
    """**kalın**, __italik__ ve [[yer tutucu]] (sarı) işaretlerini işler."""
    import re
    for tok in re.split(r"(\*\*.+?\*\*|__.+?__|\[\[.+?\]\]|`.+?`)", text):
        if not tok:
            continue
        if tok.startswith("**"):
            r = p.add_run(tok[2:-2]); r.bold = True
        elif tok.startswith("__"):
            r = p.add_run(tok[2:-2]); r.italic = True
        elif tok.startswith("`"):
            r = p.add_run(tok[1:-1]); r.font.name = "Consolas"; r.font.size = Pt(9)
        elif tok.startswith("[["):
            r = p.add_run("[" + tok[2:-2] + "]"); r.font.highlight_color = WD_COLOR_INDEX.YELLOW
        else:
            p.add_run(tok)
    return p


STY = {st.style_id: st for st in d.styles}
def H1(t): d.add_paragraph(t, style=STY["Heading1"])
def H2(t): d.add_paragraph(t, style=STY["Heading2"])


def P(t, size=None, align_just=True):
    p = d.add_paragraph(style="Normal")
    add_runs(p, t)
    if align_just:
        p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    if size:
        for r in p.runs: r.font.size = Pt(size)
    return p


def BUL(items):
    for t in items:
        p = d.add_paragraph(style=STY["ListParagraph"])
        pPr = p._p.get_or_add_pPr()
        numPr = OxmlElement("w:numPr")
        il = OxmlElement("w:ilvl"); il.set(qn("w:val"), "0")
        ni = OxmlElement("w:numId"); ni.set(qn("w:val"), BULLET_NUM)
        numPr.append(il); numPr.append(ni); pPr.append(numPr)
        add_runs(p, t)


# şablondaki madde işareti numaralandırmasını bul
import re as _re
_tpl = docx.Document(TEMPLATE)
BULLET_NUM = "1"
for p in _tpl.paragraphs:
    if p.style.name == "List Paragraph":
        n = p._p.find(".//" + qn("w:numId"))
        if n is not None:
            BULLET_NUM = n.get(qn("w:val")); break


def caption(t):
    p = d.add_paragraph(style="Normal")
    add_runs(p, t)
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    for r in p.runs:
        r.italic = True; r.font.size = Pt(9); r.font.color.rgb = CAP
    return p


def figure(fname, cap, width=6.3):
    path = os.path.join(FIG, fname)
    if os.path.exists(path):
        p = d.add_paragraph(style="Normal"); p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p.paragraph_format.keep_with_next = True
        p.add_run().add_picture(path, width=Inches(width))
    else:
        P(f"[[Şekil: outputs/figures/{fname}]]", align_just=False)
    caption(cap)


def _cell_fmt(cell, fill=None):
    tcPr = cell._tc.get_or_add_tcPr()
    b = OxmlElement("w:tcBorders")
    for side in ("top", "left", "bottom", "right"):
        e = OxmlElement(f"w:{side}"); e.set(qn("w:val"), "single"); e.set(qn("w:sz"), "4"); e.set(qn("w:color"), "C9C7E3")
        b.append(e)
    tcPr.append(b)
    if fill:
        s = OxmlElement("w:shd"); s.set(qn("w:val"), "clear"); s.set(qn("w:color"), "auto"); s.set(qn("w:fill"), fill)
        tcPr.append(s)
    m = OxmlElement("w:tcMar")
    for side, w in (("top", 40), ("left", 80), ("bottom", 40), ("right", 80)):
        e = OxmlElement(f"w:{side}"); e.set(qn("w:type"), "dxa"); e.set(qn("w:w"), str(w)); m.append(e)
    tcPr.append(m)


def table(header, rows, widths=None, size=8.5, first_col_bold=True, cap=None):
    t = d.add_table(rows=1 + len(rows), cols=len(header))
    t.alignment = 1
    for j, h in enumerate(header):
        c = t.rows[0].cells[j]; _cell_fmt(c, "1B1A3A")
        p = c.paragraphs[0]; p.paragraph_format.space_after = Pt(0)
        r = p.add_run(h); r.bold = True; r.font.size = Pt(size); r.font.color.rgb = RGBColor(255, 255, 255)
    for i, row in enumerate(rows, 1):
        for j, v in enumerate(row):
            c = t.rows[i].cells[j]; _cell_fmt(c, "ECEAFD" if (j == 0 and first_col_bold) else None)
            p = c.paragraphs[0]; p.paragraph_format.space_after = Pt(0)
            add_runs(p, str(v))
            for r in p.runs:
                r.font.size = Pt(size)
                if j == 0 and first_col_bold: r.bold = True
    # başlık satırı her sayfada tekrar
    trPr = t.rows[0]._tr.get_or_add_trPr(); h = OxmlElement("w:tblHeader"); h.set(qn("w:val"), "true"); trPr.append(h)
    if not widths:
        widths = [6.7 / len(header)] * len(header)
    tot_w = sum(widths)
    widths = [w * 6.7 / tot_w for w in widths]
    t.autofit = False
    tblPr = t._tbl.tblPr
    for e in tblPr.findall(qn("w:tblW")): tblPr.remove(e)
    tw = OxmlElement("w:tblW"); tw.set(qn("w:w"), str(int(6.7 * 1440))); tw.set(qn("w:type"), "dxa"); tblPr.append(tw)
    lay = OxmlElement("w:tblLayout"); lay.set(qn("w:type"), "fixed"); tblPr.append(lay)
    grid = t._tbl.tblGrid
    for gc, w in zip(grid.findall(qn("w:gridCol")), widths):
        gc.set(qn("w:w"), str(int(w * 1440)))
    for row in t.rows:
        for j, w in enumerate(widths):
            row.cells[j].width = Inches(w)
    if cap:
        caption(cap)
    else:
        d.add_paragraph(style="Normal").paragraph_format.space_after = Pt(0)
    return t


def fill_cell(cell, text):
    p = cell.paragraphs[0]
    runs = p.runs
    runs[0].text = text; runs[0].font.color.rgb = RGBColor(0, 0, 0)
    for r in runs[1:]:
        r._r.getparent().remove(r._r)
    for extra in cell.paragraphs[1:]:
        extra._p.getparent().remove(extra._p)


def X(key, default=None):
    """sonuçlara bağlı yorum metni (TXT json); yoksa sarı yer tutucu."""
    if key in TXT:
        return TXT[key]
    return default if default is not None else f"[[{key}: sonuçlar gelince yazılacak]]"


def f4(x):
    return f"{float(x):.4f}".replace(".", ",")


# ------------------------------------------------------------------ sonuçları oku
cfgA = read_json("modelA_best_config.json") or {}
cfgB = read_json("modelB_best_config.json") or {}
base_val = read_json("baseline_val_results.json") or {}
nb = int(cfgA.get("n_blocks", 4))
TEAM_A = "Mohamed Ashraf Mohamed Sayed"
TEAM_B = "Moustafa Mohamed Hamdy Mohamed"

# ------------------------------------------------------------------ kapak
hdr = d.sections[0].header.paragraphs[0]
for r in hdr.runs:
    r.text = r.text.replace("DLXXX", "FET312").replace("<GrupAdı>", "GeoVision")
for p in body.iter(qn("w:t")):
    if p.text and "DLXXX" in p.text:
        p.text = p.text.replace("DLXXX", "FET312")
tpl_text(cover_title, "ImageNet ön eğitimi, uydu görüntülerinde arazi kullanımı sınıflandırmasında sıfırdan "
                      "tasarlanan bir CNN'i geçer mi, özellikle eğitim verisi azken?")
tpl_text(cover_sub, "EuroSAT (RGB) üzerinde GeoVisionNet (sıfırdan) ile MobileNetV2/ResNet50 aktarım öğrenmesi "
                    "senaryolarının (B1/B2/B3) karşılaştırılması")
ct = docx.table.Table(cover_tbl, d)
vals = ["GeoVision", "Görüntü", "Sınıflandırma (10 sınıf)",
        "EuroSAT RGB, Helber vd. [1], github.com/phelber/eurosat, MIT lisansı",
        f"GeoVisionNet: {nb} evrişim bloğu + GAP + Dropout + Linear, rastgele başlatma",
        "torchvision ImageNet-1K ağırlıklı MobileNetV2 ve ResNet50; B1 öznitelik çıkarma, B2 kısmi, B3 tam ince ayar",
        "https://github.com/mohamed-ashraf31/GeoVision",
        TXT.get("video_url", "<https://youtu.be/…>"),
        TXT.get("date", "<GG Ay YYYY>")]
for row, v in zip(ct.rows, vals):
    fill_cell(row.cells[1], v)
    if v.startswith("<"):
        for r in row.cells[1].paragraphs[0].runs: r.font.highlight_color = WD_COLOR_INDEX.YELLOW
tt = docx.table.Table(team_tbl, d)
team = [(TEAM_A, "22040301236", "Veri hattı ve bölünmeler, temel modeller, A modeli (GeoVisionNet), hiperparametre ayarı (NB1–NB2)"),
        (TEAM_B, "22040301194", "B modelleri (MobileNetV2, ResNet50; B1/B2/B3), test değerlendirmesi, hata analizi, video (NB3–NB4)")]
for row, vals_ in zip(tt.rows[1:], team):
    for c, v in zip(row.cells, vals_):
        fill_cell(c, v)
tt._tbl.remove(tt.rows[3]._tr)   # isteğe bağlı üçüncü üye satırı

# sayfa sonu
d.add_paragraph().add_run().add_break(docx.enum.text.WD_BREAK.PAGE)

# ------------------------------------------------------------------ Özet
p = d.add_paragraph(style="Normal"); r = p.add_run("Özet"); r.bold = True; r.font.size = Pt(13); r.font.color.rgb = INK
P(X("ozet"))

# ------------------------------------------------------------------ 1
H1("1. Problem tanımı")
H2("1.1 Görev ve motivasyon")
P("Sentinel-2 uydu görüntülerinden arazi kullanım ve arazi örtüsü sınıfının (orman, otoyol, yerleşim, nehir, tarla vb.) "
  "otomatik olarak belirlenmesi; şehir planlama, tarımsal izleme ve çevresel değişimin takibi gibi uygulamalarda harita "
  "üretimini hızlandırır. Bu çıktıyı belediyeler, tarım kurumları ve çevre izleme ekipleri kullanabilir. Problem kolay "
  "değildir: görüntüler yalnızca 64 × 64 pikseldir (10 m/piksel), bazı sınıflar görsel olarak çok benzerdir "
  "(AnnualCrop–PermanentCrop, Highway–River, HerbaceousVegetation–Pasture) ve etiketli uydu verisi toplamak pahalıdır. "
  "Bu nedenle, doğal fotoğraflarla (ImageNet) öğrenilmiş özelliklerin bu alana ne kadar aktarılabildiği ve az etiketli "
  "veride ne kadar fayda sağladığı pratik bir sorudur.")
H2("1.2 Veri türü, görev türü ve araştırma sorusu")
P("**Veri türü:** görüntü (RGB). **Görev türü:** 10 sınıflı sınıflandırma. **Araştırma sorusu:** EuroSAT üzerinde, "
  "ImageNet ağırlıklarıyla başlatılıp uyarlanan MobileNetV2/ResNet50, sıfırdan eğitilen özgün CNN modelimiz "
  "GeoVisionNet'ten test kümesinde daha yüksek makro-F1 elde eder mi ve bu fark eğitim verisinin yalnızca %10'u "
  "kullanıldığında daha mı büyüktür?")
H2("1.3 Metrikler ve başarı ölçütü")
P("**Ana metrik makro-F1'dir:** sınıflar tam dengeli olmadığından (2.000–3.000 görüntü) her sınıfa eşit ağırlık verir. "
  "Ek olarak doğruluk, sınıf bazında duyarlılık (recall) ve karışıklık matrisi raporlanır. **Başarı ölçütü** (öneride "
  "tanımlandığı gibi): doğrulamaya göre seçilen en iyi B senaryosunun test makro-F1'i A'dan, tohumlar arası standart "
  "sapmayı (SS) aşan bir farkla yüksekse aktarım öğrenmesi işe yaramıştır; bu fark %10 veride belirgin biçimde büyüyorsa "
  "ön eğitimin asıl faydası az veri durumundadır.")

# ------------------------------------------------------------------ 2
H1("2. Proje planı ve ekip")
H2("2.1 Zaman çizelgesi")
table(["Hafta", "Gerçekleştirilen çalışma", "Sorumlu"], [
    ["9–10", "Problem ve veri seti seçimi; proje önerisi (27 Kasım 2026)", "Herkes"],
    ["11", "Veri hattı, katmanlı bölünmenin kaydı, temel modeller (NB1); GeoVisionNet ve adım adım tasarım (NB2)", "M. A. M. Sayed"],
    ["12", "A modelinin hiperparametre ayarı ve 3 tohumla son eğitimi; ImageNet ağırlıklarının hazırlanması", "M. A. M. Sayed"],
    ["13", "B1/B2/B3 senaryoları, öğrenme oranı ayarı ve %10 veri deneyi (NB3); proje kliniği", "M. M. H. Mohamed"],
    ["Final", "Test kümesinde tek seferlik değerlendirme, hata analizi (NB4); rapor, video, depo", "Herkes"],
], widths=[0.7, 4.6, 1.4])
H2("2.2 Bireysel katkılar")
P(f"**{TEAM_A}:** Not Defteri 1 (veri hattı, katmanlı %70/%15/%15 bölünme ve %10 alt küme, normalleştirme "
  "istatistikleri, çoğunluk sınıfı ve renk histogramı + lojistik regresyon temel modelleri), Not Defteri 2 (GeoVisionNet "
  "tasarımı, A0→A4 adım adım tasarım deneyi, ızgara araması, 3 tohumla son eğitim) ve ortak `geovision.py` modülü. "
  f"**{TEAM_B}:** Not Defteri 3 (MobileNetV2 ve ResNet50 ile B1/B2/B3 senaryoları, öğrenme oranı seçimi), Not Defteri 4 "
  "(test değerlendirmesi, karşılaştırma tablosu, hata analizi) ve sunum videosu. Rapor birlikte yazılmıştır.")

# ------------------------------------------------------------------ 3
H1("3. İlgili çalışmalar")
P("Helber vd. [1] EuroSAT veri setini tanıtmış ve ImageNet üzerinde önceden eğitilmiş GoogLeNet ve ResNet-50'nin ince "
  "ayarıyla RGB sürümünde yaklaşık %98,6 doğruluk raporlamıştır; bu çalışma hem veri setimizin hem de aktarım "
  "öğrenmesinin bu görevde güçlü olduğunun kaynağıdır. He vd. [2] artık bağlantılarla (ResNet) çok derin ağların "
  "eğitilebileceğini göstermiştir; ResNet50'yi büyük kapasiteli B modeli olarak kullanıyoruz. Sandler vd. [3] ters artık "
  "bloklar ve doğrusal darboğazlarla hafif MobileNetV2'yi önermiştir; düşük hesaplama bütçesi nedeniyle ana B modelimizdir. "
  "Yosinski vd. [4] alt katman özelliklerinin genel, üst katmanların ise göreve özgü olduğunu ve aktarılabilirliğin "
  "kaynak–hedef benzerliğiyle azaldığını göstermiştir; B1/B2/B3 senaryolarımız bu fikri doğrudan test eder. Ioffe ve "
  "Szegedy [5] BatchNorm'u önermiştir; GeoVisionNet'te her evrişimden sonra kullanılır. **Projemizin katkısı:** "
  "aynı bölünme, aynı veri artırma ve karşılaştırılabilir bütçeyle, sıfırdan tasarlanan küçük bir CNN'i üç farklı "
  "uyarlama derinliğindeki iki ön eğitimli modelle, hem tam veride hem de %10 veride, 3 tohumla adil biçimde karşılaştırmak.")

# ------------------------------------------------------------------ 4
H1("4. Veri seti")
H2("4.1 Kaynak, lisans ve toplanma süreci")
P("EuroSAT [1], ESA Copernicus programının Sentinel-2 uydusundan 34 Avrupa ülkesinde alınmış görüntülerden Helber vd. "
  "tarafından hazırlanmıştır. Görüntüler 64 × 64 piksellik karelere bölünmüş ve her kare, ilgili arazi kullanım sınıfına "
  "göre elle doğrulanarak etiketlenmiştir. Çalışmada 13 bantlı multispektral sürüm yerine RGB sürümü kullanılmıştır. "
  "Veri seti MIT lisansıyla akademik kullanıma açıktır [7] ve `torchvision.datasets.EuroSAT` ile indirilmiştir [6].")
H2("4.2 Veri setinin özeti")
table(["Özellik", "Değer"], [
    ["Örnek sayısı", "27.000 görüntü"],
    ["Bir örnek", "64 × 64 piksel RGB görüntü (uint8), 10 m/piksel"],
    ["Hedef", "10 sınıf: AnnualCrop, Forest, HerbaceousVegetation, Highway, Industrial, Pasture, PermanentCrop, "
              "Residential, River, SeaLake; sınıf başına en az 2.000 (Pasture), en çok 3.000"],
    ["Modellerin kullandığı girdi", "A: 3 × 64 × 64, eğitim istatistikleriyle normalleştirilmiş; B: bilineer olarak "
                                    "3 × 128 × 128'e büyütülmüş, ImageNet istatistikleriyle normalleştirilmiş"],
    ["Kullanılan alt küme ve nedeni", "Eğitim kümesinin katmanlı %10'u (1.890 görüntü): ön eğitimin az veride faydasını "
                                      "ölçmek için; doğrulama ve test kümeleri aynı kalır"],
], widths=[1.9, 4.8], cap="Tablo 1. EuroSAT RGB veri setinin özeti.")
H2("4.3 Aktarım öğrenmesi için kaynak veri (B modeli)")
P("B modellerinde torchvision'ın ImageNet-1K (1,28 milyon doğal fotoğraf, 1.000 sınıf) üzerinde eğitilmiş "
  "`MobileNet_V2_Weights.IMAGENET1K_V2` (top-1 %72,15) ve `ResNet50_Weights.IMAGENET1K_V2` (top-1 %80,86) ağırlıkları "
  "kullanılmıştır [2], [3], [6]. Kenar, doku ve renk gibi alt düzey özellikler uydu görüntülerine de aktarılabilir; tarla "
  "desenleri, orman dokusu ve su yüzeyleri bu tür özelliklerle ayırt edilir. Ancak kaynak (yandan çekilmiş nesne "
  "fotoğrafları) ile hedef (yukarıdan bakan 64 × 64 uydu kareleri) arasında belirgin bir alan farkı vardır; bu yüzden "
  "ağın ne kadarının uyarlanacağı (B1/B2/B3) önemlidir. ImageNet Sentinel-2 karelerini içermediği için ön eğitim verisi "
  "test örneklerimizi içermez.")
H2("4.4 Eğitim, doğrulama ve test bölünmesi")
table(["Bölünme", "Örnek", "Nasıl oluşturuldu"], [
    ["Eğitim", "18.900", "%70, sınıflara göre katmanlı, tohum 42 (scikit-learn train_test_split)"],
    ["Eğitim %10", "1.890", "Eğitim kümesinin katmanlı %10'u (aynı tohum); yalnızca az veri deneyinde"],
    ["Doğrulama", "4.050", "%15, katmanlı; tüm model ve hiperparametre seçimleri yalnızca burada"],
    ["Test", "4.050", "%15, katmanlı; resmî test kümesi olmadığından ayrıldı; en sonda bir kez kullanıldı (NB4)"],
], widths=[1.1, 0.8, 4.8], cap="Tablo 2. Veri bölünmeleri.")
P("Bölünme, dosya yollarıyla birlikte `outputs/splits/eurosat_split_seed42.json` dosyasına kaydedilmiş ve temel model, "
  "A ve B için aynen kullanılmıştır; yükleme sırasında kümelerin ayrık olduğu ve %10 alt kümenin eğitim kümesinin içinde "
  "kaldığı otomatik olarak kontrol edilir. Sınıf oranları tüm bölünmelerde aynıdır (en büyük fark 0,00 puan). EuroSAT'ta "
  "kare konumları yayımlanmadığından komşu karelerin farklı bölünmelere düşmesi engellenemez (bkz. §11).")
H2("4.5 Etik ve yanlılık")
P("Veri kişisel bilgi içermez; 10 m çözünürlükte bireyler, araçlar veya binalar tek tek ayırt edilemez. Ancak görüntüler "
  "yalnızca Avrupa'dan alınmıştır: Avrupa dışındaki tarım desenleri, yapı tipleri veya kurak bölgeler temsil edilmez ve "
  "model bu bölgelerde daha kötü çalışabilir. Ayrıca bulutsuz sahneler seçildiği için mevsim ve hava koşulu çeşitliliği "
  "sınırlıdır. Model, karar destek amacıyla kullanılmalı; resmî arazi kayıtları veya cezai kararlar için tek başına "
  "kullanılmamalıdır.")

# ------------------------------------------------------------------ 5
H1("5. Veri keşfi")
H2("5.1 Veri nasıl görünüyor?")
figure("class_examples.png", "Şekil 1. Her sınıftan örnek EuroSAT görüntüleri (64 × 64 RGB).", width=4.3)
H2("5.2 Hedef dağılımı")
P("Sınıf başına görüntü sayısı 2.000 (Pasture) ile 3.000 (AnnualCrop, Forest, HerbaceousVegetation, Residential, SeaLake) "
  "arasındadır; çoğunluk sınıfının oranı %11,1, en küçük sınıfınki %7,4'tür. Dengesizlik hafiftir, ancak doğruluk "
  "büyük sınıflara daha fazla ağırlık verdiğinden ana metrik olarak makro-F1 seçilmiştir. Katmanlı bölünme sayesinde "
  "sınıf oranları eğitim, doğrulama, test ve %10 alt kümede aynıdır (Ek B, Şekil B1); bu nedenle sınıf ağırlıklandırması "
  "kullanılmamıştır.")
H2("5.3 Veri kalitesi")
P("Eksik veya bozuk görüntü yoktur; tüm görüntüler 64 × 64 RGB'dir ve 27.000 görüntünün tamamı yüklenmiştir. Görsel "
  "inceleme ve renk histogramı temel modelinin sonuçları (Highway ve River sınıflarında düşük duyarlılık, sırasıyla "
  "0,264 ve 0,475) şu riskleri gösterir: (i) Highway ve River kareleri ince, uzun bir çizgi ve çevresindeki tarladan "
  "oluşur, yalnızca renge bakan bir model bunları ayıramaz; (ii) AnnualCrop ve PermanentCrop benzer düzenli tarla "
  "dokusuna sahiptir; (iii) bazı karelerde sınıf etiketi karenin yalnızca bir kısmını kaplar (örneğin yerleşim içinde "
  "yeşil alan), bu da etiket gürültüsüne yol açar. Filigran veya kimlik sütunu gibi bir kısayol bulunmamıştır.")

# ------------------------------------------------------------------ 6
H1("6. Veri hazırlama")
H2("6.1 Ön işleme")
P("Görüntüler [0, 1] aralığına ölçeklenir. **A modeli** için kanal ortalaması (R, G, B) = (0,3439; 0,3800; 0,4075) ve "
  "std'si = (0,2024; 0,1367; 0,1154) **yalnızca eğitim kümesinden** hesaplanmıştır (`train_norm_stats.json`). **B "
  "modelleri** için ön eğitimli ağırlıkların beklediği ön işleme uygulanır: 64 × 64 görüntüler bilineer olarak 128 × 128'e "
  "büyütülür ve ImageNet ortalaması (0,485; 0,456; 0,406) ve std'si (0,229; 0,224; 0,225) ile normalleştirilir.")
H2("6.2 Veri artırma")
P("Yalnızca eğitim kümesinde, her örneğe bağımsız olarak rastgele yatay çevirme (p = 0,5), dikey çevirme (p = 0,5) ve "
  "k·90° döndürme (k ∈ {0, 1, 2, 3}) uygulanır. Uydu görüntülerinde \"yukarı\" yönü anlamsız olduğundan bu dönüşümler "
  "etiketi değiştirmez ve görüntüye yapay piksel eklemez. Doğrulama ve test kümelerinde artırma yapılmaz. A ve B aynı "
  "artırmayı kullanır.")
H2("6.3 Veri yükleyiciler")
P("Colab'ın 2 çekirdekli CPU'sunda PIL tabanlı DataLoader darboğaz oluşturduğundan, 27.000 görüntü bir kez uint8 tensör "
  "olarak GPU belleğine (≈ 330 MB) alınır; artırma, büyütme ve normalleştirme GPU'da batch bazında yapılır. Yığın boyutu "
  "128'dir; eğitim kümesi her epoch'ta sabit tohumlu bir üreteçle karıştırılır, doğrulama ve test karıştırılmaz. Sınıf "
  "dengesizliği hafif olduğundan ağırlıklandırma veya yeniden örnekleme yapılmamıştır.")

# ------------------------------------------------------------------ 7
H1("7. Modeller")
H2("7.1 Temel model")
lrC = base_val.get("color_hist_logreg", {}).get("C", 10.0)
P(f"(i) **Çoğunluk sınıfı:** her görüntü için eğitim kümesindeki en sık sınıf (AnnualCrop) tahmin edilir. (ii) **Renk "
  f"histogramı + lojistik regresyon:** her kanal için 32 kutulu normalleştirilmiş renk histogramı (96 öznitelik), "
  f"standartlaştırma ve çok sınıflı lojistik regresyon; düzenlileştirme katsayısı C ∈ {{0,01; 0,1; 1; 10}} arasından "
  f"doğrulama makro-F1'ine göre seçilmiştir (C = {lrC:g}). Doğrulamada çoğunluk sınıfı makro-F1 = 0,0200 (doğruluk "
  f"0,1111), renk histogramı + LR makro-F1 = 0,6437 (doğruluk 0,6531) verir; her derin modelin geçmesi gereken alt "
  f"sınır budur.")
H2("7.2 A modeli: sıfırdan")
chans = [32 * 2 ** i for i in range(nb)]
blk_par = []
ci = 3
for c in chans:
    blk_par.append(9 * ci * c + 2 * c + 9 * c * c + 2 * c); ci = c
lin = ci * 10 + 10
tot = sum(blk_par) + lin
P(f"GeoVisionNet ekibimizin tasarımıdır: {nb} evrişim bloğu, her blok [Conv3×3 – BatchNorm – ReLU] × 2 + MaxPool(2) "
  f"yapısındadır ve kanal sayısı her blokta iki katına çıkar. Büyük tam bağlı katmanlar yerine Global Average Pooling "
  f"(GAP) kullanılarak parametre sayısı düşük tutulmuş ve aşırı öğrenme azaltılmıştır. BatchNorm kullanıldığından "
  f"evrişimlerde bias yoktur; ağırlıklar Kaiming (He) başlatmasıyla rastgele başlatılır.")
rows = [["Girdi", "3 × 64 × 64", "—"]]
s = 64
for i, (c, n_) in enumerate(zip(chans, blk_par), 1):
    s //= 2
    rows.append([f"Blok {i}: [Conv3×3({c}) – BN – ReLU] × 2 + MaxPool", f"{c} × {s} × {s}", f"{n_:,}".replace(",", ".")])
rows.append([f"GAP → Dropout({cfgA.get('dropout', 0.5):g}) → Linear({ci}, 10)", "10", f"{lin:,}".replace(",", ".")])
rows.append(["Toplam (tümü eğitilebilir)", "", f"**{tot:,}**".replace(",", ".")])
table(["Katman", "Çıktı şekli", "Parametre"], rows, widths=[3.9, 1.3, 1.2],
      cap="Tablo 3. A modelinin (GeoVisionNet, seçilen yapılandırma) mimarisi.")

abl = read_csv("modelA_ablation.csv")
P("Mimari doğrudan son hâliyle kurulmamış; en basit CNN'den başlanarak her adımda tek bir değişiklik eklenmiştir "
  "(tohum 42, tam veri, aynı bütçe; Tablo 4). " + X("ablation_yorum"))
if abl:
    k = list(abl[0].keys())
    def g(r, *names):
        for n in names:
            for kk in r:
                if kk.startswith(n): return r[kk]
        return ""
    rows = []
    for r in abl:
        rows.append([g(r, "varyant"), g(r, "değişiklik"), f"{int(float(g(r, 'eğitilebilir'))):,}".replace(",", "."),
                     f4(g(r, "val makro-F1")),
                     (("+" if float(g(r, "Δ")) > 0 else "") + f4(g(r, "Δ"))) if g(r, "Δ") else "—",
                     f4(g(r, "eğitim doğr.")), f"{g(r, 'en iyi epoch')} / {g(r, 'çalışan epoch')}"])
    table(["Varyant", "Değişiklik", "Param.", "Val makro-F1", "Δ", "Eğitim − val doğr.", "En iyi / çalışan epoch"], rows,
          widths=[0.6, 2.2, 0.8, 0.85, 0.75, 0.85, 0.85], cap="Tablo 4. A modelinin adım adım tasarımı (doğrulama kümesi).")
else:
    table(["Varyant", "Değişiklik", "Val makro-F1"], [
        ["A0", "3 blok, BN yok, artırma/dropout/wd yok (en basit CNN)", "[[…]]"],
        ["A1", "+ BatchNorm", "[[…]]"], ["A2", "+ 4. blok (256 kanal)", "[[…]]"],
        ["A3", "+ veri artırma (çevirme, 90° döndürme)", "[[…]]"], ["A4", "+ dropout 0,5 + ağırlık çürümesi 1e-4", "[[…]]"]],
        widths=[0.8, 4.3, 1.3], cap="Tablo 4. A modelinin adım adım tasarımı (doğrulama kümesi).")

H2("7.3 B modeli: aktarım öğrenmesi")
P("Her iki ön eğitimli modelin orijinal 1.000 sınıflı sınıflandırıcısı atılmış ve yerine kendi tasarladığımız başlık "
  "eklenmiştir: GAP → Dropout(0,2) → Linear(öznitelik, 10). Üç senaryo **aynı ön eğitimli başlangıç noktasından** "
  "uygulanır: **B1** gövde tamamen dondurulur, yalnızca başlık eğitilir; **B2** B1'in en iyi ağırlıklarından başlanır, "
  "son bloklar (ResNet50: `layer4`; MobileNetV2: son 4 ters artık blok + son 1×1 evrişim) başlıkla birlikte daha küçük "
  "öğrenme oranıyla eğitilir; **B3** B1'den başlanır ve tüm katmanlar eğitilir. Önce başlığın eğitilmesi, rastgele "
  "başlatılan başlığın büyük gradyanlarının ön eğitimli ağırlıkları bozmasını önler. Dondurulan katmanlardaki "
  "BatchNorm'lar eğitim sırasında da `eval` modunda tutulur; böylece ImageNet istatistikleri korunur.")
sp = read_csv("modelB_scenario_params.csv")
lrB = cfgB.get("lr", {})
def lr_of(a, s):
    v = lrB.get(a, {}).get(str(s))
    return f"{v:g}" if v is not None else ("1e-3" if s == 1 else "[[…]]")
fallback = {("mobilenet_v2", 1): (12810, 2236682), ("mobilenet_v2", 2): (1694154, 2236682),
            ("mobilenet_v2", 3): (2236682, 2236682), ("resnet50", 1): (20490, 23528522),
            ("resnet50", 2): (14985226, 23528522), ("resnet50", 3): (23528522, 23528522)}
if sp:
    for r in sp:
        sc = int(r["senaryo"][1]) if r["senaryo"].startswith("B") else {"B1": 1}.get(r["senaryo"], None)
    def par(a, s):
        for r in sp:
            if r["model"] == a and r["senaryo"].startswith(f"B{s}"):
                return int(r["eğitilebilir param."]), int(r["toplam param."])
        return fallback[(a, s)]
else:
    par = lambda a, s: fallback[(a, s)]
def pp(a, s):
    t, T = par(a, s)
    return f"{t:,} / {T:,} (%{100 * t / T:.1f})".replace(",", ".").replace("(%", "(%")
rows = []
for a, an, b2 in [("mobilenet_v2", "MobileNetV2", "features[14–18] + başlık"), ("resnet50", "ResNet50", "layer4 + başlık")]:
    rows += [[f"{an} B1. Öznitelik çıkarma", "yalnızca yeni başlık", pp(a, 1), lr_of(a, 1)],
             [f"{an} B2. Kısmi ince ayar", b2, pp(a, 2), lr_of(a, 2)],
             [f"{an} B3. Tam ince ayar", "tüm katmanlar", pp(a, 3), lr_of(a, 3)]]
table(["Senaryo", "Eğitilen katmanlar", "Eğitilebilir / toplam param.", "Öğrenme oranı"], rows,
      widths=[2.0, 1.7, 2.1, 0.9], cap="Tablo 5. B modelinin aktarım öğrenmesi senaryoları (öğrenme oranları doğrulamayla seçildi).")

# ------------------------------------------------------------------ 8
H1("8. Eğitim ve model seçimi")
H2("8.1 Eğitim ayarları")
table(["Ayar", "A modeli", "B modeli (B1 / B2 / B3)"], [
    ["Kayıp fonksiyonu", "CrossEntropyLoss", "CrossEntropyLoss"],
    ["Optimizasyon ve öğrenme oranı", f"AdamW, lr {cfgA.get('lr', '[[…]]'):g}" if cfgA else "AdamW, lr [[…]]",
     "AdamW; B1 1e-3, B2/B3 Tablo 5"],
    ["Öğrenme oranı takvimi", "Kosinüs azaltım (T = 30)", "Kosinüs azaltım (her aşamanın en fazla epoch'u)"],
    ["Yığın boyutu", "128", "128"],
    ["En fazla epoch ve erken durdurma", "30; doğrulama makro-F1'inde sabır 5", "B1 ≤ 10 + B2/B3 ≤ 20 (toplam ≤ 30); sabır 5"],
    ["Düzenlileştirme", f"Dropout {cfgA.get('dropout', 0.5):g}, ağırlık çürümesi {cfgA.get('weight_decay', 1e-4):g}, BN, veri artırma",
     "Dropout 0,2, ağırlık çürümesi 1e-4, veri artırma"],
    ["Tohumlar", "42, 43, 44", "42, 43, 44"],
    ["Donanım", "Colab T4 GPU, AMP (float16)", "Colab T4 GPU, AMP (float16)"],
], widths=[1.9, 2.3, 2.5], cap="Tablo 6. Eğitim ayarları (çalıştırma süreleri Tablo 7'de).")
H2("8.2 Hiperparametre seçimi ve adil karşılaştırma")
tuneA = read_csv("modelA_tuning.csv"); tuneB = read_csv("modelB_tuning.csv")
P("**A modeli:** A4 yapısı üzerinde iki aşamalı ızgara araması (tohum 42, tam veri): önce öğrenme oranı ∈ {3e-4, 1e-3, "
  "3e-3} × ağırlık çürümesi ∈ {1e-4, 1e-2} (6 çalıştırma), ardından en iyi lr/wd ile blok sayısı ∈ {3, 4, 5} × dropout "
  "∈ {0,3; 0,5} (5 yeni çalıştırma); toplam 11 deneme. **B modeli:** B1 öğrenme oranı yönergedeki tipik değerde "
  "(1e-3) sabit tutulmuş; B2 için {1e-4, 3e-4}, B3 için {1e-5, 1e-4} her iki mimaride ızgarayla denenmiştir (8 deneme). "
  "Tüm seçimler **yalnızca doğrulama makro-F1'ine** göre yapılmış, en iyi B senaryosu da doğrulamaya göre seçilmiştir. "
  + (f"Seçilen A yapılandırması: lr {cfgA['lr']:g}, ağırlık çürümesi {cfgA['weight_decay']:g}, {cfgA['n_blocks']} blok, "
     f"dropout {cfgA['dropout']:g}. " if cfgA else "[[Seçilen A yapılandırması]]. ")
  + "Tam arama tabloları Ek A'dadır. **Adil karşılaştırma:** temel model, A ve B aynı kayıtlı bölünmeyi, aynı veri "
  "artırmayı ve aynı bütçeyi (en fazla 30 epoch, sabır 5, aynı 3 tohum) kullanır; %10 deneyinde hiperparametreler "
  "yeniden ayarlanmaz. B modelleri daha büyük girdi (128 × 128) kullanır, bu fark maliyet olarak Tablo 7'de görülür.")

# ------------------------------------------------------------------ 9
H1("9. Sonuçlar")
H2("9.1 Öğrenme eğrileri")
figure("learning_curves_A_vs_B_mobilenet_v2_full.png",
       "Şekil 2. Öğrenme eğrileri, tam eğitim verisi, tohum 42: A (GeoVisionNet) ve MobileNetV2 B1/B2/B3 (ResNet50: Ek B, Şekil B2; %10 veri: Şekil B6–B7). Kesikli: "
       "eğitim kaybı, düz: doğrulama kaybı; ★ seçilen epoch; dikey noktalı çizgi ince ayarın başladığı epoch.")
P(X("egriler_yorum"))

H2("9.2 Karşılaştırma tablosu (doğrulama ve test)")
fin = read_csv("final_test_results.csv")
def final_table(veri, no):
    if not fin:
        table(["Model"], [["[[final_test_results.csv]]"]], cap=f"Tablo {no}.")
        return
    rows = []
    for r in fin:
        if r["eğitim verisi"] != veri: continue
        m = r["model"].replace("Temel: ", "Temel: ")
        rows.append([m, r["eğitilebilir param."].replace(",", "."), r["dondurulan katmanlar"],
                     r["ort. epoch"], r["ort. süre (dk)"],
                     r["val makro-F1"].replace(".", ","), r["test makro-F1"].replace(".", ","),
                     r["test doğruluk"].replace(".", ",")])
    def star(v):
        return f"**{v.replace(' ★', '')} ★**" if "★" in v else v
    rows = [r[:5] + [star(x) for x in r[5:]] for r in rows]
    table(["Model", "Eğitilebilir param.", "Dondurulan katmanlar", "Ort. epoch", "Ort. süre (dk)",
           "Val makro-F1", "Test makro-F1", "Test doğruluk"], rows, size=7,
          widths=[1.55, 0.8, 1.15, 0.45, 0.5, 0.85, 0.85, 0.85],
          cap=f"Tablo {no}. {'Tam' if veri == 'tam' else '%10'} eğitim verisi: temel modeller, A ve B1/B2/B3; "
              f"3 tohum üzerinden ortalama ± SS. ★: her sütunda en iyi değer. Epoch ve süre B2/B3'te B1'i de içerir.")
P("Tablo 7 tam eğitim verisinde tüm modelleri tek tabloda verir; aynı tablonun %10 alt küme sürümü Ek A, Tablo A4'tedir. "
  "Doğrulama sütunu model seçimine, test sütunları son değerlendirmeye aittir.")
final_table("tam", 7)
P(X("tablo_yorum"))

H2("9.3 Son test sonucu")
P("Doğrulamaya göre seçilen A ve B modelleri ve temel modeller, NB4'te test kümesinde **bir kez** değerlendirilmiştir "
  "(`model.eval()` ve `torch.no_grad()`; tahminler `test_predictions_v2.npz` dosyasına kaydedilir ve yeniden "
  "hesaplanmaz). " + X("test_yorum"))

H2("9.4 Sıfırdan model ve aktarım öğrenmesi karşılaştırması")
gaps = read_csv("research_question_gaps.csv")
def gaps_table():
    rows = [[r["B senaryosu"], r["eğitim verisi"], r["A test makro-F1"].replace(".", ","),
             r["B test makro-F1"].replace(".", ","), f4(r["fark (B − A)"]).replace("0,", "0,") if r["fark (B − A)"] else "",
             r["fark > SS ?"]] for r in gaps]
    table(["B senaryosu", "Veri", "A test makro-F1", "B test makro-F1", "Fark (B − A)", "Fark > SS?"], rows, size=7.5,
          widths=[2.1, 0.5, 1.15, 1.15, 0.85, 0.75],
          cap="Tablo A3. Her B senaryosunun A'ya göre test makro-F1 farkı ve öneride tanımlanan başarı ölçütü.")
figure("final_test_macro_f1.png", width=5.6, cap="Şekil 3. Tam ve %10 eğitim verisinde test makro-F1 (ortalama ± SS, 3 tohum).")
P(X("karsilastirma_yorum"))

# ------------------------------------------------------------------ 10
H1("10. Hata analizi ve yorumlama")
H2("10.1 Hatalara genel bakış")
figure("test_confusion_full.png", width=5.7, cap="Şekil 4. Test kümesi karışıklık matrisleri (tam veri, tohum 42; satıra göre "
       "normalleştirilmiş): solda en iyi A, sağda doğrulamaya göre en iyi B.")
if have("final_per_class_recall.csv"):
    rr = list(csv.reader(open(os.path.join(RES, "final_per_class_recall.csv"), encoding="utf-8")))
    short = lambda m: m.replace("Temel: renk histogramı + LR", "Histogram+LR").replace("A: GeoVisionNet (sıfırdan)", "A").replace("B3: ResNet50 tam ince ayar", "B3 ResNet50")
    head = ["Sınıf"] + [f"{short(m)} ({v})" for v, m in zip(rr[0][1:], rr[1][1:])]
    rows = [[r[0]] + [f"{float(x):.3f}".replace(".", ",") for x in r[1:]] for r in rr[2:]]
    table(head, rows, size=7.5, cap="Tablo 9. Sınıf bazında test duyarlılığı (recall), 3 tohum ortalaması; B = doğrulamaya göre en iyi B (ResNet50 B3).")
P(X("hata_genel_yorum"))
H2("10.2 Tipik hatalar")
fig_err = TXT.get("err_fig")
if fig_err:
    for fn, cp in fig_err:
        figure(fn, cp, width=6.3)
P(X("tipik_hata_yorum"))
H2("10.3 Araştırma sorusunun yanıtı")
P(X("rq_yanit"))

# ------------------------------------------------------------------ 11
H1("11. Sınırlılıklar ve gelecek çalışmalar")
BUL([
    "**Coğrafi yakınlık sızıntısı:** EuroSAT kare konumlarını yayımlamadığından komşu kareler farklı bölünmelere "
    "düşebilir; bu, test skorlarını tüm modeller için biraz iyimser yapabilir. Konum bilgisi olan bir veri setinde "
    "bölge bazlı bölünme yapılmalıdır.",
    "**Yalnızca RGB bantları:** 13 bantlı multispektral sürüm (özellikle yakın kızılötesi) bitki örtüsü sınıflarını "
    "ayırmada yardımcı olabilirdi; ImageNet ağırlıkları 3 kanallı olduğundan RGB seçilmiştir.",
    "**Girdi boyutu:** B modelleri için 64 × 64 görüntüler 128 × 128'e büyütülmüştür; bu yeni bilgi eklemez ama hesaplama "
    "maliyetini artırır. 224 × 224 veya uzaktan algılama verisiyle ön eğitilmiş ağırlıklar (örn. SSL4EO, BigEarthNet) "
    "denenebilir.",
    "**Sınırlı arama ve tohum sayısı:** hiperparametre araması tek tohumla ve küçük bir ızgarayla yapılmıştır; 3 tohum "
    "küçük farkları ayırmak için yetersiz kalabilir. %10 deneyinde hiperparametreler yeniden ayarlanmamıştır.",
    "**Tek veri seti ve veri miktarı:** sonuçlar yalnızca EuroSAT için geçerlidir; %25 ve %50 veriyle bir öğrenme eğrisi "
    "(veri miktarına karşı makro-F1) aktarımın faydasının nerede kaybolduğunu daha net gösterebilir.",
])

# ------------------------------------------------------------------ 12
H1("12. Yeniden üretilebilirlik")
P("**Ortam:** Google Colab, T4 GPU, Python 3, PyTorch ve torchvision (sürümler not defterlerinin ilk hücresinde "
  "yazdırılır), scikit-learn, NumPy, pandas, matplotlib; tüm bağımlılıklar `requirements.txt` dosyasındadır. "
  "**Tohumlar:** bölünme için 42; eğitim için 42, 43, 44 (`gv.set_seed`). **Veri:** `torchvision.datasets.EuroSAT` ile "
  "otomatik indirilir; bölünme `outputs/splits/eurosat_split_seed42.json` dosyasındadır. **Ağırlıklar:** torchvision "
  "`IMAGENET1K_V2` ağırlıkları otomatik indirilir. **Sıra:** not defterleri 1 → 2 → 3 → 4 sırasıyla çalıştırılır; her "
  "tablo ve şekil `outputs/results` ve `outputs/figures` klasörlerine kaydedilir. Eğitim kontrol noktaları Google "
  "Drive'a yazıldığından, bağlantı koparsa not defterini yeniden çalıştırmak eğitimi kaldığı yerden sürdürür.")
P("**Depo içeriği** (github.com/mohamed-ashraf31/GeoVision): `README.md` (kurulum ve çalıştırma), `requirements.txt`, "
  "`geovision.py` (ortak veri hattı, modeller, eğitim döngüsü, metrikler ve şekiller), "
  "`notebooks/…_GeoVision_FET312_1.ipynb` (veri ve temel modeller), `_2` (A modeli), `_3` (B modelleri), `_4` (test "
  "değerlendirmesi ve hata analizi), sonuç tabloları, şekiller ve sunum videosu (.mp4).")

# ------------------------------------------------------------------ 13
H1("13. Sonuç")
P(X("sonuc"))

# ------------------------------------------------------------------ Kaynakça
H1("Kaynakça")
for ref in [
    "[1] P. Helber, B. Bischke, A. Dengel ve D. Borth, “EuroSAT: A novel dataset and deep learning benchmark for land use "
    "and land cover classification,” __IEEE J. Sel. Topics Appl. Earth Observ. Remote Sens.__, c. 12, s. 7, ss. 2217–2226, 2019.",
    "[2] K. He, X. Zhang, S. Ren ve J. Sun, “Deep residual learning for image recognition,” in __Proc. IEEE CVPR__, 2016, ss. 770–778.",
    "[3] M. Sandler, A. Howard, M. Zhu, A. Zhmoginov ve L.-C. Chen, “MobileNetV2: Inverted residuals and linear "
    "bottlenecks,” in __Proc. IEEE CVPR__, 2018, ss. 4510–4520.",
    "[4] J. Yosinski, J. Clune, Y. Bengio ve H. Lipson, “How transferable are features in deep neural networks?,” in "
    "__Proc. NeurIPS__, 2014, ss. 3320–3328.",
    "[5] S. Ioffe ve C. Szegedy, “Batch normalization: Accelerating deep network training by reducing internal covariate "
    "shift,” in __Proc. ICML__, 2015, ss. 448–456.",
    "[6] TorchVision maintainers and contributors, “TorchVision: PyTorch's computer vision library,” 2016. [Çevrimiçi]. "
    "Erişim: https://github.com/pytorch/vision",
    "[7] P. Helber vd., “EuroSAT veri seti,” 2019. [Çevrimiçi]. Erişim: https://github.com/phelber/eurosat",
]:
    P(ref, size=9, align_just=False)

# ------------------------------------------------------------------ Ekler
H1("Ekler")
P("**Ek A. Hiperparametre arama tabloları** (doğrulama kümesi, tohum 42, tam veri).")
if tuneA:
    rows = [[f"{float(r['lr']):g}", f"{float(r['weight_decay']):g}", r["n_blocks"], f"{float(r['dropout']):g}",
             f4(r["val_macro_f1"]), r["best_epoch"], f"{float(r['time_min']):.1f}"] for r in tuneA]
    table(["lr", "wd", "Blok", "Dropout", "Val makro-F1", "En iyi epoch", "Süre (dk)"], rows, size=8,
          first_col_bold=False, cap="Tablo A1. A modeli ızgara araması (en iyiden kötüye).")
if tuneB:
    rows = [[r["model"], r["senaryo"], f"{float(r['lr']):g}", f4(r["val_macro_f1"]), r["en iyi epoch"],
             f"{float(r['süre (dk)']):.1f}"] for r in tuneB]
    table(["Model", "Senaryo", "lr", "Val makro-F1", "En iyi epoch", "Süre (dk)"], rows, size=8,
          cap="Tablo A2. B modeli öğrenme oranı seçimi.")
if gaps: gaps_table()
final_table("%10", "A4")
P("**Ek B. Ek şekiller.**")
for fn, cp in [("class_distribution.png", "Şekil B1. Sınıf başına görüntü sayısı."),
               ("learning_curves_A_vs_B_resnet50_full.png", "Şekil B2. Öğrenme eğrileri, tam veri, tohum 42: A ve ResNet50 B1/B2/B3."),("modelA_ablation_curves.png", "Şekil B3. A modelinin adım adım tasarımında öğrenme eğrileri."),
               ("modelA_tuning.png", "Şekil B4. A modeli hiperparametre araması."),
               ("modelA_learning_curves_full.png", "Şekil B5. GeoVisionNet, tam veri, 3 tohum."),
               ("learning_curves_A_vs_B_mobilenet_v2_10pct.png", "Şekil B6. Öğrenme eğrileri, %10 veri: A ve MobileNetV2 B1/B2/B3."),
               ("learning_curves_A_vs_B_resnet50_10pct.png", "Şekil B7. Öğrenme eğrileri, %10 veri: A ve ResNet50 B1/B2/B3."),
               ("test_confusion_10pct.png", "Şekil B8. Test karışıklık matrisleri, %10 veri."),
               ("errors_B3_resnet50_AnnualCrop_as_PermanentCrop.png", "Şekil B9. B (ResNet50 B3): gerçek AnnualCrop → tahmin PermanentCrop, en emin olunan 8 hata.")]:
    if os.path.exists(os.path.join(FIG, fn)) or not os.path.isdir(FIG):
        figure(fn, cp, width=6.0)

d.core_properties.title = "GeoVision · FET312 Final Projesi Raporu"
d.core_properties.author = "GeoVision"
d.save(DEST)
print("kaydedildi:", DEST)
