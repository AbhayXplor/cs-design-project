import zipfile, io, os

def create_simple_human_docx(filepath):
    content_types = '''<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">
  <Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>
  <Default Extension="xml" ContentType="application/xml"/>
  <Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>
  <Override PartName="/word/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.styles+xml"/>
</Types>'''

    rels = '''<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
  <Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/>
  <Relationship Id="rId2" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="word/styles.xml"/>
</Relationships>'''

    styles = '''<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<w:styles xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">
  <w:docDefaults>
    <w:rPrDefault>
      <w:rPr>
        <w:rFonts w:ascii="Calibri" w:hAnsi="Calibri" w:cs="Calibri"/>
        <w:sz w:val="22"/>
        <w:color w:val="1F2937"/>
      </w:rPr>
    </w:rPrDefault>
    <w:pPrDefault>
      <w:pPr>
        <w:spacing w:line="276" w:lineRule="auto" w:after="120"/>
      </w:pPr>
    </w:pPrDefault>
  </w:docDefaults>
</w:styles>'''

    def x(text):
        return (text.replace("&", "&amp;")
                    .replace("<", "&lt;")
                    .replace(">", "&gt;")
                    .replace('"', "&quot;")
                    .replace("'", "&apos;"))

    doc_parts = []
    doc_parts.append('''<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">
<w:body>''')

    def add_p(text, bold=False, italic=False, size=22, color="1F2937", align="left", space_before=0, space_after=120):
        jc = f'<w:jc w:val="{align}"/>' if align != "left" else ''
        b = '<w:b/>' if bold else ''
        i = '<w:i/>' if italic else ''
        sp = f'<w:spacing w:before="{space_before}" w:after="{space_after}" w:line="276" w:lineRule="auto"/>'
        doc_parts.append(f'''
        <w:p>
          <w:pPr>{jc}{sp}</w:pPr>
          <w:r>
            <w:rPr>
              <w:rFonts w:ascii="Calibri" w:hAnsi="Calibri"/>
              {b}{i}
              <w:sz w:val="{size}"/>
              <w:color w:val="{color}"/>
            </w:rPr>
            <w:t xml:space="preserve">{x(text)}</w:t>
          </w:r>
        </w:p>''')

    def add_heading(text, level=1):
        if level == 1:
            add_p(text, bold=True, size=28, color="1E3A8A", space_before=220, space_after=120)
        elif level == 2:
            add_p(text, bold=True, size=24, color="1E40AF", space_before=160, space_after=80)
        elif level == 3:
            add_p(text, bold=True, size=22, color="1F2937", space_before=120, space_after=60)

    def add_field(label, val):
        doc_parts.append(f'''
        <w:p>
          <w:pPr><w:spacing w:before="60" w:after="80" w:line="276" w:lineRule="auto"/></w:pPr>
          <w:r>
            <w:rPr><w:b/><w:sz w:val="22"/><w:color w:val="1E3A8A"/></w:rPr>
            <w:t xml:space="preserve">{x(label)}: </w:t>
          </w:r>
          <w:r>
            <w:rPr><w:sz w:val="22"/><w:color w:val="1F2937"/></w:rPr>
            <w:t xml:space="preserve">{x(val)}</w:t>
          </w:r>
        </w:p>''')

    def add_bullet(bold_prefix, text):
        doc_parts.append(f'''
        <w:p>
          <w:pPr>
            <w:ind w:left="360" w:hanging="180"/>
            <w:spacing w:before="40" w:after="60" w:line="276" w:lineRule="auto"/>
          </w:pPr>
          <w:r>
            <w:rPr><w:b/><w:color w:val="2563EB"/></w:rPr>
            <w:t xml:space="preserve">• </w:t>
          </w:r>
          <w:r>
            <w:rPr><w:b/><w:sz w:val="22"/><w:color w:val="1E40AF"/></w:rPr>
            <w:t xml:space="preserve">{x(bold_prefix)}: </w:t>
          </w:r>
          <w:r>
            <w:rPr><w:sz w:val="22"/><w:color w:val="1F2937"/></w:rPr>
            <w:t xml:space="preserve">{x(text)}</w:t>
          </w:r>
        </w:p>''')

    # Top Header
    add_p("GULF MEDICAL UNIVERSITY | THUMBAY GROUP", bold=True, size=22, color="991B1B", align="center", space_after=40)
    add_p("THUMBAY INTERNATIONAL RESEARCH GRANT", bold=True, size=28, color="1E3A8A", align="center", space_after=40)
    add_p("Format for submission of Letter of Intent", bold=True, size=22, color="4B5563", align="center", space_after=180)

    # Table 1: Metadata
    table_xml = '''
    <w:tbl>
      <w:tblPr>
        <w:tblW w:w="9360" w:type="dxa"/>
        <w:tblBorders>
          <w:top w:val="single" w:sz="6" w:space="0" w:color="D1D5DB"/>
          <w:left w:val="single" w:sz="6" w:space="0" w:color="D1D5DB"/>
          <w:bottom w:val="single" w:sz="6" w:space="0" w:color="D1D5DB"/>
          <w:right w:val="single" w:sz="6" w:space="0" w:color="D1D5DB"/>
          <w:insideH w:val="single" w:sz="4" w:space="0" w:color="E5E7EB"/>
          <w:insideV w:val="single" w:sz="4" w:space="0" w:color="E5E7EB"/>
        </w:tblBorders>
        <w:tblCellMar>
          <w:top w:w="120" w:type="dxa"/>
          <w:left w:w="160" w:type="dxa"/>
          <w:bottom w:w="120" w:type="dxa"/>
          <w:right w:w="160" w:type="dxa"/>
        </w:tblCellMar>
      </w:tblPr>
    '''

    rows = [
        ("Title", "Pre-Shift Voice Health Check for Commercial Drivers: Using Simple Voice Biomarkers to Detect Driver Fatigue and Prevent Road Accidents"),
        ("Researcher Name", "Abhay Jithendra"),
        ("Researcher Title", "Student"),
        ("Institution", "BITS Pilani, Dubai Campus"),
        ("Department", "Department of Computer Science"),
        ("Focus Area", "Occupational Health and Preventive Medicine"),
        ("GMU collaborating faculty", "Department of Community Medicine, Gulf Medical University (Faculty in Occupational Health and Preventive Medicine)"),
        ("Research Aim 1", "Check if simple voice measurements like pitch changes, voice stability, and pause times can reliably show when a commercial driver is exhausted."),
        ("Research Aim 2", "Build a system that can tell when a tired driver is trying to hide their fatigue, by comparing what they say with how their voice actually sounds."),
        ("Research Aim 3", "Test the system on 150 drivers in the UAE across different native languages so it works fairly for everyone, including drivers who naturally talk quietly or deeply."),
        ("Research Aim 4", "Set clear ethical rules so that when a driver is flagged as tired, they get a rest break and water, with no salary cuts or penalties.")
    ]

    for label, val in rows:
        table_xml += f'''
        <w:tr>
          <w:tc>
            <w:tcPr>
              <w:tcW w:w="2600" w:type="dxa"/>
              <w:shd w:val="clear" w:color="auto" w:fill="F3F4F6"/>
            </w:tcPr>
            <w:p><w:pPr><w:spacing w:before="40" w:after="40"/></w:pPr><w:r><w:rPr><w:b/><w:sz w:val="20"/><w:color w:val="1E3A8A"/></w:rPr><w:t>{x(label)}</w:t></w:r></w:p>
          </w:tc>
          <w:tc>
            <w:tcPr><w:tcW w:w="6760" w:type="dxa"/></w:tcPr>
            <w:p><w:pPr><w:spacing w:before="40" w:after="40"/></w:pPr><w:r><w:rPr><w:sz w:val="20"/><w:color w:val="1F2937"/></w:rPr><w:t>{x(val)}</w:t></w:r></w:p>
          </w:tc>
        </w:tr>'''
    table_xml += '</w:tbl>'
    doc_parts.append(table_xml)

    add_heading("Research Project (1000 words)", level=1)
    
    add_field("Title", "Pre-Shift Voice Health Check for Commercial Drivers: Using Simple Voice Biomarkers to Detect Driver Fatigue and Prevent Road Accidents")
    
    add_heading("Layman summary of the project:", level=2)
    add_p(
        "Commercial bus, taxi, and delivery drivers in the UAE work long hours under heavy traffic and hot weather. Research shows that more than 30 percent of serious road crashes involve driver exhaustion and lack of sleep. Right now, companies check drivers using two bad methods: either a touchscreen tablet where drivers just tap 'I am fine' so they do not lose their pay, or in-cabin cameras that watch their faces all day. Drivers hate the cameras because they feel spied on, and cameras only warn someone after their eyes are already closing on the road.",
        size=21
    )
    add_p(
        "Our project creates a fast, 90-second voice check-in at the depot before the driver starts their shift. A computer asks a few casual questions, like how they slept and how they are feeling. While the driver talks, the system measures their vocal cords. When someone is physically exhausted, their vocal cords lose tension: their pitch drops, their voice becomes flat, and they take longer pauses before answering. You cannot easily fake your vocal cords. If an exhausted driver says 'I am totally fine', the voice check catches that they are pushing through tiredness. Fatigued drivers are given water, rest, and a quick health review before taking passengers on the road, with no salary cuts.",
        size=21
    )

    add_heading("Introduction:", level=2)
    add_p(
        "Commercial driving is hard on the human body. In the UAE, drivers often work split shifts and deal with constant traffic. Over time, poor sleep leads to high blood pressure, chronic fatigue, and slowed reaction times. The biggest gap in road safety today is that companies only check driver health once a year during medical renewals, or they rely on daily self-declaration forms. But self-declaration does not work because drivers work on shift targets. If admitting you are tired means losing a day's income, almost every driver will say they feel great.",
        size=21
    )

    add_heading("Beneficiaries (Who benefits from this work?):", level=2)
    add_bullet("Commercial Drivers", "Drivers get a daily health safety net. It catches severe exhaustion before it causes a heart issue or a crash, and replaces annoying video surveillance with a quick, respectful voice chat.")
    add_bullet("Transport Companies and Fleet Operators", "Fleet managers save money on repair bills, insurance claims, and legal costs from avoidable crashes, while keeping their vehicles running safely.")
    add_bullet("The Traveling Public", "Every passenger on a public bus, taxi, or school bus knows the person behind the wheel was checked and is wide awake.")
    add_bullet("Gulf Medical University and Doctors", "Provides clinical researchers at GMU with real-world data on how work stress and sleep loss show up in the human voice across different nationalities.")

    add_heading("How This Changes the Current Situation:", level=2)
    add_p(
        "Right now, transport safety is either completely blind (asking drivers to tick a box) or uncomfortably invasive (putting cameras on drivers all day). Drivers often put tape over cameras or wear dark sunglasses to avoid false alarms. Our system changes this completely. Instead of watching drivers while they drive, we do a quick 90-second check before the keys are handed over. Drivers see it as a helpful health check, not as a boss spying on them.",
        size=21
    )

    add_heading("Technology and Ethical Guidelines:", level=2)
    add_p(
        "The technology works by recording 90 seconds of speech through a depot kiosk microphone. It looks at four simple vocal signs: fundamental pitch (how high or low the voice is), pitch variation (how expressive or flat the voice sounds), volume energy, and the length of pauses between words. To make sure it is fair, the system spends a driver's first seven days learning their normal voice. That way, someone who naturally speaks with a deep or quiet voice is never unfairly penalized.",
        size=21
    )
    add_p(
        "We have set three strict ethical rules for this project: First, it is strictly non-punitive. If a driver is flagged as tired, company rules must state that they get rest and water without losing pay. Second, complete privacy. We do not store recordings of what the driver said to listen in on them; we only save the numbers representing their voice pitch and pauses. Third, a computer never fires or suspends a driver; it only recommends a rest break, and a human supervisor or doctor makes any serious decision.",
        size=21
    )

    add_heading("Research question:", level=2)
    add_p(
        "Can a 90-second morning voice check accurately detect when a commercial driver is too tired to drive safely, even when the driver claims they are feeling fine?",
        bold=True, size=21, color="1E3A8A"
    )

    add_heading("Objectives:", level=2)
    add_bullet("Objective 1", "Measure normal voice pitch, voice stability, and pause lengths across 150 drivers from different home countries (India, Pakistan, Philippines, Egypt, and local UAE).")
    add_bullet("Objective 2", "Compare the voice scores against proven medical tests, like reaction time tests on a screen and standard doctor sleepiness questionnaires.")
    add_bullet("Objective 3", "Test how well the system catches drivers who try to act alert when they are actually sleep-deprived.")
    add_bullet("Objective 4", "Run a 6-month live pilot at a local transport depot to see how drivers and supervisors use the system day to day.")

    add_heading("Research impact:", level=2)
    add_p(
        "For science, this project shows how voice analysis can move out of university hospitals and into everyday workplaces. For the UAE, it directly helps national goals to lower road traffic deaths. For Gulf Medical University, it creates a new digital health tool that can later be used to spot other health problems, like clinical depression, respiratory trouble, or stroke recovery.",
        size=21
    )

    add_heading("Outline of the methods:", level=2)
    add_p(
        "Phase 1 (Months 1 to 3): Get ethics approval from the Gulf Medical University review committee. Sign an agreement with a local transport company and enroll 150 volunteer drivers. Spend the first two weeks recording their baseline voices.",
        size=20
    )
    add_p(
        "Phase 2 (Months 4 to 8): Place two check-in voice kiosks at the depot. Drivers do the 90-second voice check every morning before their shift. Once a week, they also take a quick 3-minute screen reaction test so we can double-check the voice findings against their real reflex speed.",
        size=20
    )
    add_p(
        "Phase 3 (Months 9 to 12): Analyze the data with GMU medical faculty to see how accurate the system was. Write up the results and publish a practical guide for fleet companies on how to use voice checks ethically.",
        size=20
    )

    add_heading("Budget outline:", level=2)
    
    budget_tbl = '''
    <w:tbl>
      <w:tblPr>
        <w:tblW w:w="9360" w:type="dxa"/>
        <w:tblBorders>
          <w:top w:val="single" w:sz="6" w:space="0" w:color="D1D5DB"/>
          <w:left w:val="single" w:sz="6" w:space="0" w:color="D1D5DB"/>
          <w:bottom w:val="single" w:sz="6" w:space="0" w:color="D1D5DB"/>
          <w:right w:val="single" w:sz="6" w:space="0" w:color="D1D5DB"/>
          <w:insideH w:val="single" w:sz="4" w:space="0" w:color="E5E7EB"/>
          <w:insideV w:val="single" w:sz="4" w:space="0" w:color="E5E7EB"/>
        </w:tblBorders>
        <w:tblCellMar>
          <w:top w:w="100" w:type="dxa"/><w:left w:w="140" w:type="dxa"/>
          <w:bottom w:w="100" w:type="dxa"/><w:right w:w="140" w:type="dxa"/>
        </w:tblCellMar>
      </w:tblPr>
      <w:tr>
        <w:tc><w:tcPr><w:tcW w:w="4200" w:type="dxa"/><w:shd w:val="clear" w:color="auto" w:fill="1E3A8A"/></w:tcPr><w:p><w:r><w:rPr><w:b/><w:sz w:val="20"/><w:color w:val="FFFFFF"/></w:rPr><w:t>Item</w:t></w:r></w:p></w:tc>
        <w:tc><w:tcPr><w:tcW w:w="3760" w:type="dxa"/><w:shd w:val="clear" w:color="auto" w:fill="1E3A8A"/></w:tcPr><w:p><w:r><w:rPr><w:b/><w:sz w:val="20"/><w:color w:val="FFFFFF"/></w:rPr><w:t>Details</w:t></w:r></w:p></w:tc>
        <w:tc><w:tcPr><w:tcW w:w="1400" w:type="dxa"/><w:shd w:val="clear" w:color="auto" w:fill="1E3A8A"/></w:tcPr><w:p><w:r><w:rPr><w:b/><w:sz w:val="20"/><w:color w:val="FFFFFF"/></w:rPr><w:t>Cost (AED)</w:t></w:r></w:p></w:tc>
      </w:tr>
      <w:tr>
        <w:tc><w:p><w:r><w:rPr><w:b/></w:rPr><w:t>Clinical and Research Support</w:t></w:r></w:p></w:tc>
        <w:tc><w:p><w:r><w:t>GMU medical doctor guidance and a research assistant to help collect driver data at the depot</w:t></w:r></w:p></w:tc>
        <w:tc><w:p><w:r><w:t>35,000</w:t></w:r></w:p></w:tc>
      </w:tr>
      <w:tr>
        <w:tc><w:p><w:r><w:rPr><w:b/></w:rPr><w:t>Kiosk Hardware and Microphones</w:t></w:r></w:p></w:tc>
        <w:tc><w:p><w:r><w:t>Two touchscreen check-in kiosks with noise-canceling microphones for noisy bus depots</w:t></w:r></w:p></w:tc>
        <w:tc><w:p><w:r><w:t>18,000</w:t></w:r></w:p></w:tc>
      </w:tr>
      <w:tr>
        <w:tc><w:p><w:r><w:rPr><w:b/></w:rPr><w:t>Driver Participant Stipends</w:t></w:r></w:p></w:tc>
        <w:tc><w:p><w:r><w:t>Modest gift cards for 150 drivers who take part in the weekly testing sessions</w:t></w:r></w:p></w:tc>
        <w:tc><w:p><w:r><w:t>15,000</w:t></w:r></w:p></w:tc>
      </w:tr>
      <w:tr>
        <w:tc><w:p><w:r><w:rPr><w:b/></w:rPr><w:t>Cloud and Computing Costs</w:t></w:r></w:p></w:tc>
        <w:tc><w:p><w:r><w:t>Secure, encrypted server hosting to store acoustic data safely</w:t></w:r></w:p></w:tc>
        <w:tc><w:p><w:r><w:t>8,000</w:t></w:r></w:p></w:tc>
      </w:tr>
      <w:tr>
        <w:tc><w:p><w:r><w:rPr><w:b/></w:rPr><w:t>Report Publishing and Community Sharing</w:t></w:r></w:p></w:tc>
        <w:tc><w:p><w:r><w:t>Publishing the final research paper open-access and sharing findings with UAE transport managers</w:t></w:r></w:p></w:tc>
        <w:tc><w:p><w:r><w:t>9,000</w:t></w:r></w:p></w:tc>
      </w:tr>
      <w:tr>
        <w:tc><w:tcPr><w:shd w:val="clear" w:color="auto" w:fill="F3F4F6"/></w:tcPr><w:p><w:r><w:rPr><w:b/><w:color w:val="1E3A8A"/></w:rPr><w:t>Total Grant Request</w:t></w:r></w:p></w:tc>
        <w:tc><w:tcPr><w:shd w:val="clear" w:color="auto" w:fill="F3F4F6"/></w:tcPr><w:p><w:r><w:rPr><w:b/><w:color w:val="1E3A8A"/></w:rPr><w:t>12-month pilot project</w:t></w:r></w:p></w:tc>
        <w:tc><w:tcPr><w:shd w:val="clear" w:color="auto" w:fill="F3F4F6"/></w:tcPr><w:p><w:r><w:rPr><w:b/><w:color w:val="1E3A8A"/></w:rPr><w:t>AED 85,000</w:t></w:r></w:p></w:tc>
      </w:tr>
    </w:tbl>
    '''
    doc_parts.append(budget_tbl)

    add_heading("Publications related to the project:", level=2)
    add_bullet("DeVault et al. (2014)", "Shows that flat voice pitch and long speaking pauses indicate mental distress and tiredness in conversational health interviews.")
    add_bullet("Williamson et al. (2011)", "Comprehensive study linking driver fatigue and delayed reaction times to commercial truck and bus crashes.")
    add_bullet("Jithendra, A. (2026, Prepared Paper)", "Non-Invasive Voice Prosody Screening for Fleet Driver Fatigue: System Design and Pilot Baseline Results.")

    add_heading("Signatures:", level=2)
    sig_tbl = '''
    <w:tbl>
      <w:tblPr>
        <w:tblW w:w="9360" w:type="dxa"/>
        <w:tblBorders>
          <w:top w:val="single" w:sz="6" w:space="0" w:color="D1D5DB"/>
          <w:left w:val="none"/><w:right w:val="none"/>
          <w:bottom w:val="single" w:sz="6" w:space="0" w:color="D1D5DB"/>
          <w:insideH w:val="none"/><w:insideV w:val="none"/>
        </w:tblBorders>
      </w:tblPr>
      <w:tr>
        <w:tc>
          <w:tcPr><w:tcW w:w="4680" w:type="dxa"/></w:tcPr>
          <w:p><w:pPr><w:spacing w:before="120" w:after="80"/></w:pPr><w:r><w:rPr><w:b/></w:rPr><w:t>Applicant Signature:</w:t></w:r></w:p>
          <w:p><w:pPr><w:spacing w:before="60" w:after="40"/></w:pPr><w:r><w:t>_____________________________________________</w:t></w:r></w:p>
          <w:p><w:pPr><w:spacing w:before="40" w:after="40"/></w:pPr><w:r><w:t>Abhay Jithendra (Student)</w:t></w:r></w:p>
          <w:p><w:pPr><w:spacing w:before="40" w:after="40"/></w:pPr><w:r><w:t>BITS Pilani, Dubai Campus</w:t></w:r></w:p>
        </w:tc>
        <w:tc>
          <w:tcPr><w:tcW w:w="4680" w:type="dxa"/></w:tcPr>
          <w:p><w:pPr><w:spacing w:before="120" w:after="80"/></w:pPr><w:r><w:rPr><w:b/></w:rPr><w:t>GMU Collaborator Signature:</w:t></w:r></w:p>
          <w:p><w:pPr><w:spacing w:before="60" w:after="40"/></w:pPr><w:r><w:t>_____________________________________________</w:t></w:r></w:p>
          <w:p><w:pPr><w:spacing w:before="40" w:after="40"/></w:pPr><w:r><w:t>Collaborating Faculty, Gulf Medical University</w:t></w:r></w:p>
          <w:p><w:pPr><w:spacing w:before="40" w:after="40"/></w:pPr><w:r><w:t>Date: ________________________</w:t></w:r></w:p>
        </w:tc>
      </w:tr>
    </w:tbl>
    '''
    doc_parts.append(sig_tbl)

    doc_parts.append('</w:body></w:document>')
    full_doc = "".join(doc_parts)

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, 'w', zipfile.ZIP_DEFLATED) as z:
        z.writestr('[Content_Types].xml', content_types)
        z.writestr('_rels/.rels', rels)
        z.writestr('word/styles.xml', styles)
        z.writestr('word/document.xml', full_doc)

    with open(filepath, 'wb') as f:
        f.write(buf.getvalue())
    print(f"Generated clean human docx at: {filepath} ({os.path.getsize(filepath)} bytes)")

create_simple_human_docx("public/assets/grant/Thumbay_Research_Grant_LOI_Driver_Safety.docx")
create_simple_human_docx("/.aistudio/artifacts/brain/c0215b16-87e1-45d5-9c9b-1df9e1bb2ef3/Thumbay_Research_Grant_LOI_Driver_Safety.docx")
