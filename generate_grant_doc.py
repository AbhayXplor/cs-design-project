import zipfile, io, os

def create_styled_docx(filepath):
    # XML templates for a professional DOCX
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
        <w:color w:val="262626"/>
      </w:rPr>
    </w:rPrDefault>
    <w:pPrDefault>
      <w:pPr>
        <w:spacing w:line="276" w:lineRule="auto" w:after="120"/>
      </w:pPr>
    </w:pPrDefault>
  </w:docDefaults>
</w:styles>'''

    # Build document.xml with clean XML elements
    # Helper to escape XML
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

    def add_p(text, bold=False, italic=False, size=22, color="262626", align="left", space_before=0, space_after=120):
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
            add_p(text, bold=True, size=30, color="003366", space_before=240, space_after=140)
        elif level == 2:
            add_p(text, bold=True, size=26, color="004C87", space_before=180, space_after=100)
        elif level == 3:
            add_p(text, bold=True, size=23, color="1F497D", space_before=140, space_after=80)

    def add_field(label, val):
        doc_parts.append(f'''
        <w:p>
          <w:pPr><w:spacing w:before="60" w:after="80" w:line="276" w:lineRule="auto"/></w:pPr>
          <w:r>
            <w:rPr><w:b/><w:sz w:val="22"/><w:color w:val="003366"/></w:rPr>
            <w:t xml:space="preserve">{x(label)}: </w:t>
          </w:r>
          <w:r>
            <w:rPr><w:sz w:val="22"/><w:color w:val="262626"/></w:rPr>
            <w:t xml:space="preserve">{x(val)}</w:t>
          </w:r>
        </w:p>''')

    def add_bullet(bold_prefix, text):
        doc_parts.append(f'''
        <w:p>
          <w:pPr>
            <w:ind w:left="400" w:hanging="200"/>
            <w:spacing w:before="40" w:after="60" w:line="276" w:lineRule="auto"/>
          </w:pPr>
          <w:r>
            <w:rPr><w:b/><w:color w:val="004C87"/></w:rPr>
            <w:t xml:space="preserve">• </w:t>
          </w:r>
          <w:r>
            <w:rPr><w:b/><w:sz w:val="22"/><w:color w:val="1F497D"/></w:rPr>
            <w:t xml:space="preserve">{x(bold_prefix)}: </w:t>
          </w:r>
          <w:r>
            <w:rPr><w:sz w:val="22"/><w:color w:val="262626"/></w:rPr>
            <w:t xml:space="preserve">{x(text)}</w:t>
          </w:r>
        </w:p>''')

    # Header representation
    add_p("GULF MEDICAL UNIVERSITY | THUMBAY GROUP", bold=True, size=24, color="7F1D1D", align="center", space_after=40)
    add_p("THUMBAY INTERNATIONAL RESEARCH GRANT", bold=True, size=32, color="003366", align="center", space_after=60)
    add_p("Format for Submission of Letter of Intent (LOI)", bold=True, size=24, color="475569", align="center", space_after=200)

    # Table 1: Applicant & Project Overview
    # Represented as formatted structured table in openxml
    table_xml = '''
    <w:tbl>
      <w:tblPr>
        <w:tblW w:w="9360" w:type="dxa"/>
        <w:tblBorders>
          <w:top w:val="single" w:sz="6" w:space="0" w:color="CCCCCC"/>
          <w:left w:val="single" w:sz="6" w:space="0" w:color="CCCCCC"/>
          <w:bottom w:val="single" w:sz="6" w:space="0" w:color="CCCCCC"/>
          <w:right w:val="single" w:sz="6" w:space="0" w:color="CCCCCC"/>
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
        ("Project Title", "Non-Invasive Pre-Shift Affective Acoustic Screening for Commercial Fleet Operators: Preventing Fatigue-Induced Cardiovascular Strain, Burnout, and Transit Incidents"),
        ("Principal Researcher", "Abhay Jithendra"),
        ("Academic Title", "Lead Student Researcher / Biomedical Computing Fellow"),
        ("Institution", "BITS Pilani Dubai Campus / Fleet Safety Collaborative Lab"),
        ("Department", "Department of Computer Science / Bio-Signal & Intelligent Systems"),
        ("Grant Focus Area", "Occupational Health, Preventive Medicine & Digital Health Innovation"),
        ("GMU Collaborating Faculty", "Department of Community Medicine & Occupational Health, Gulf Medical University (Prof. / Consultant in Occupational Medicine & Ergonomics)"),
        ("Research Aim 1", "Establish non-invasive acoustic vocal prosody biomarkers (F0 pitch variability, jitter micro-perturbation, pause ratio) as objective indicators of acute fatigue and autonomic stress in commercial fleet drivers."),
        ("Research Aim 2", "Validate a bimodal congruence framework that cross-references driver self-reports against involuntary vocal cord biomechanics, successfully eliminating dangerous 'masking' (false negatives) and normal emotional venting (false positives)."),
        ("Research Aim 3", "Deploy and evaluate an individual 7-day longitudinal calibration model to neutralize demographic, age, and dialect biases across multicultural UAE transit driver cohorts."),
        ("Research Aim 4", "Establish ethical, non-punitive occupational health triage guidelines ensuring fleet operators use screening data strictly for preventive medical rest rather than disciplinary punitive action.")
    ]

    for label, val in rows:
        table_xml += f'''
        <w:tr>
          <w:tc>
            <w:tcPr>
              <w:tcW w:w="2600" w:type="dxa"/>
              <w:shd w:val="clear" w:color="auto" w:fill="F1F5F9"/>
            </w:tcPr>
            <w:p><w:pPr><w:spacing w:before="40" w:after="40"/></w:pPr><w:r><w:rPr><w:b/><w:sz w:val="20"/><w:color w:val="003366"/></w:rPr><w:t>{x(label)}</w:t></w:r></w:p>
          </w:tc>
          <w:tc>
            <w:tcPr><w:tcW w:w="6760" w:type="dxa"/></w:tcPr>
            <w:p><w:pPr><w:spacing w:before="40" w:after="40"/></w:pPr><w:r><w:rPr><w:sz w:val="20"/><w:color w:val="262626"/></w:rPr><w:t>{x(val)}</w:t></w:r></w:p>
          </w:tc>
        </w:tr>'''
    table_xml += '</w:tbl>'
    doc_parts.append(table_xml)

    add_heading("Research Project (1000 words)", level=1)
    
    add_field("Title", "Preventing Transit Accidents and Occupational Health Crises in Commercial Drivers via Real-Time Multimodal Affective Voice Screening")
    
    add_heading("Layman Summary of the Project", level=2)
    add_p(
        "Commercial bus, taxi, and heavy-haul drivers in the UAE and Gulf region operate under demanding conditions, often enduring long split-shifts and extreme climatic exposure. Over 30% of catastrophic transit collisions are directly linked to acute sleep deficit, chronic burnout, and cardiovascular stress. Today, transport companies rely either on crude touch-screen check-ins where exhausted drivers simply click 'I am fit to drive' to protect their wages, or intrusive video cameras that drivers resent and that only trigger after a micro-sleep has already occurred. This project introduces a respectful, 90-second conversational check-in completed during morning depot sign-in. While the driver briefly talks with an automated conversational agent about their rest and vehicle readiness, our system passively analyzes subtle physical properties of their vocal cords—such as pitch flattening, involuntary voice tremors, and delayed speech pauses. Because human vocal folds cannot consciously fake neuromuscular alertness, our system catches deceptive 'masking' before vehicles leave the depot. Crucially, the system acts as a compassionate medical safety net: fatigued drivers receive mandatory hydration, rest, and medical review rather than punitive wage cuts.",
        size=21
    )

    add_heading("Introduction & Motivation", level=2)
    add_p(
        "Occupational driving is internationally recognized as one of the most physiologically hazardous professions. In high-density urban transit corridors across the GCC, commercial operators manage multi-ton vehicles amidst intense traffic congestion. The occupational strain of shift work is compounded by circadian disruption, sleep apnea prevalence, and elevated cardiovascular morbidity. Traditional occupational health screening in fleet environments suffers from a systemic structural flaw: it is either retrospective (quarterly medical checkups that miss day-of-shift crises) or superficial (mandatory self-declaration kiosk forms). Because commercial drivers operate under shift-based financial incentives, self-reports exhibit extreme reporting bias: drivers systematically under-report severe exhaustion to safeguard their livelihoods.",
        size=21
    )

    add_heading("Beneficiaries & Stakeholders", level=2)
    add_bullet("Transit & Commercial Drivers", "Directly protects drivers from sudden cardiovascular events, microsleep crashes, and chronic burnout. Transitions fleet safety culture from punitive disciplinary surveillance to dignified preventive occupational healthcare.")
    add_bullet("Transit Authorities & Fleet Operators (RTA, Taxi Corporations, Logistics)", "Drastically reduces collision liability, third-party casualty claims, vehicle write-offs, and driver attrition rates while ensuring regulatory compliance with UAE Vision 2031 zero-fatality road safety targets.")
    add_bullet("Commuter Public & Vulnerable Road Users", "Provides daily pre-shift assurance that individuals entrusted with public transport and heavy freight are physiologically and cognitively fit for duty.")
    add_bullet("Clinical & Academic Community (GMU & Healthcare Network)", "Generates the world's first longitudinal clinical dataset correlating real-world occupational vocal prosody biomarkers with cardiovascular and sleep-deficit health outcomes in a multi-ethnic workforce.")

    add_heading("Changing the Current Spectrum: Paradigm Shift", level=2)
    add_p(
        "Current transit safety technologies occupy two undesirable extremes: either complete operational blindness (touchscreen check-boxes) or high-surveillance intrusive vision systems (continuous infrared eye-tracking cameras). Video telematics faces fierce labor pushback, union resistance, and high false-alarm rates caused by sunglasses, ethnic facial diversity, and vibration. Our proposed platform transforms the paradigm from continuous in-cabin surveillance to a rapid, non-invasive, pre-trip vocal biomarker audit. By decoupling safety clearance from invasive surveillance, drivers embrace the system as a supportive health co-pilot rather than an oppressive disciplinary tool.",
        size=21
    )

    add_heading("Technology Concept & Ethical Governance Guidelines", level=2)
    add_p(
        "The technology combines client-side acoustic signal processing with a modular, model-agnostic conversational agent architecture. A 90-second conversational exchange captures 16kHz audio, extracting fundamental frequency (F0), cycle-to-cycle frequency perturbation (jitter), Root Mean Square loudness (dB), and pause duration ratios. Rather than relying on rigid population averages, an adaptive 7-day longitudinal baseline calibrates to each driver's idiosyncratic vocal archetype (e.g., naturally soft-spoken or low-pitched speakers), ensuring absolute demographic fairness.",
        size=21
    )
    add_p(
        "Ethical guidelines are built into the fundamental governance architecture: (1) Non-Punitive Triage: An Amber or Red clearance triggers clinical rest intervals, hydration, and medical consultation without wage forfeiture; (2) Data Sovereignty & Privacy: Audio recordings are processed transiently in volatile memory; only mathematical acoustic vectors are preserved, eliminating eavesdropping risks; (3) Non-Diagnostic Boundary: The system functions as an occupational risk triage tool, strictly maintaining human-in-the-loop clinical supervision by GMU occupational health physicians.",
        size=21
    )

    add_heading("Research Question", level=2)
    add_p(
        "Can a rapid, 90-second pre-shift conversational vocal biomarker analysis objectively detect acute psychomotor fatigue and deceptive masking in commercial drivers with greater than 85% clinical congruence against validated sleepiness scales, while maintaining equitable calibration across a multicultural workforce?",
        bold=True, size=21, color="003366"
    )

    add_heading("Specific Objectives", level=2)
    add_bullet("Objective 1 (Acoustic Calibration)", "Establish normative acoustic distributions (F0 dynamic range, jitter percentage, speech pause ratios) across a cohort of 150 commercial drivers across diverse linguistic backgrounds (Arabic, Urdu, Hindi, Tagalog, English).")
    add_bullet("Objective 2 (Clinical Congruence Validation)", "Cross-validate automated acoustic readiness scores against clinical gold standards: the Karolinska Sleepiness Scale (KSS), Psychomotor Vigilance Task (PVT-B), and ambulatory blood pressure / heart rate variability metrics.")
    add_bullet("Objective 3 (Deception & Masking Detection)", "Quantify the sensitivity and specificity of the Bimodal Congruence Engine in identifying drivers who verbally assert fitness while exhibiting objective acoustic flattening (<2.5 semitones) and elevated response latency.")
    add_bullet("Objective 4 (Operational Pilot & Ethical Protocol)", "Deploy the system in a real-world depot kiosk pilot with a UAE commercial transport partner, measuring driver compliance, false alarm rates, and occupational health intervention efficacy under an IRB-approved protocol.")

    add_heading("Research Impact", level=2)
    add_p(
        "Scientifically, this project advances affective computing from synthetic laboratory benchmarks (such as USC's DAIC-WOZ) into high-stakes real-world occupational medicine. Clinically, it provides Gulf Medical University and Thumbay Hospitals with a pioneering digital biomarker framework that can be extended to screening for depression, post-stroke motor speech decline, and neurodegenerative fatigue. Socio-economically, it addresses the UAE National Road Safety Strategy by preventing severe heavy-vehicle collisions while upholding ethical labor standards for commercial drivers.",
        size=21
    )

    add_heading("Outline of the Methods (High-Level Clinical Translation)", level=2)
    add_p(
        "Phase 1: Clinical Cohort Enrollment & Ethical Approval (Months 1–3): In collaboration with Gulf Medical University's Institutional Review Board (IRB) and a licensed transport fleet partner, 150 drivers will be enrolled with full informed consent. Baseline clinical profiles, audiometric screening, and 7-day longitudinal vocal calibration will be established.",
        size=20
    )
    add_p(
        "Phase 2: Bimodal Screening & Gold-Standard Triage (Months 4–7): Enrolled drivers will complete daily 90-second check-ins before morning and evening shifts. Acoustic features will be correlated with randomized validation checks (PVT reaction timers and KSS scores). System scoring will be tested across both cloud-based reference pipelines and localized edge inference setups.",
        size=20
    )
    add_p(
        "Phase 3: Clinical Outcome Analysis & Ethical Policy Blueprint (Months 8–12): Statistical evaluation using multi-variable regression, ROC-AUC classification for fatigue detection, and demographic disparity audits. Delivery of an open-access Occupational Health Guideline for UAE transport authorities.",
        size=20
    )

    add_heading("Budget Outline (Estimated 12-Month Grant Request)", level=2)
    
    budget_tbl = '''
    <w:tbl>
      <w:tblPr>
        <w:tblW w:w="9360" w:type="dxa"/>
        <w:tblBorders>
          <w:top w:val="single" w:sz="6" w:space="0" w:color="CCCCCC"/>
          <w:left w:val="single" w:sz="6" w:space="0" w:color="CCCCCC"/>
          <w:bottom w:val="single" w:sz="6" w:space="0" w:color="CCCCCC"/>
          <w:right w:val="single" w:sz="6" w:space="0" w:color="CCCCCC"/>
          <w:insideH w:val="single" w:sz="4" w:space="0" w:color="E5E7EB"/>
          <w:insideV w:val="single" w:sz="4" w:space="0" w:color="E5E7EB"/>
        </w:tblBorders>
        <w:tblCellMar>
          <w:top w:w="100" w:type="dxa"/><w:left w:w="140" w:type="dxa"/>
          <w:bottom w:w="100" w:type="dxa"/><w:right w:w="140" w:type="dxa"/>
        </w:tblCellMar>
      </w:tblPr>
      <w:tr>
        <w:tc><w:tcPr><w:tcW w:w="4200" w:type="dxa"/><w:shd w:val="clear" w:color="auto" w:fill="003366"/></w:tcPr><w:p><w:r><w:rPr><w:b/><w:sz w:val="20"/><w:color w:val="FFFFFF"/></w:rPr><w:t>Budget Category</w:t></w:r></w:p></w:tc>
        <w:tc><w:tcPr><w:tcW w:w="3760" w:type="dxa"/><w:shd w:val="clear" w:color="auto" w:fill="003366"/></w:tcPr><w:p><w:r><w:rPr><w:b/><w:sz w:val="20"/><w:color w:val="FFFFFF"/></w:rPr><w:t>Justification &amp; Activities</w:t></w:r></w:p></w:tc>
        <w:tc><w:tcPr><w:tcW w:w="1400" w:type="dxa"/><w:shd w:val="clear" w:color="auto" w:fill="003366"/></w:tcPr><w:p><w:r><w:rPr><w:b/><w:sz w:val="20"/><w:color w:val="FFFFFF"/></w:rPr><w:t>Amount (AED)</w:t></w:r></w:p></w:tc>
      </w:tr>
      <w:tr>
        <w:tc><w:p><w:r><w:rPr><w:b/></w:rPr><w:t>Clinical Co-Investigator &amp; Research Personnel</w:t></w:r></w:p></w:tc>
        <w:tc><w:p><w:r><w:t>GMU occupational physician time, clinical research coordinator for driver consent &amp; health evaluations</w:t></w:r></w:p></w:tc>
        <w:tc><w:p><w:r><w:t>35,000</w:t></w:r></w:p></w:tc>
      </w:tr>
      <w:tr>
        <w:tc><w:p><w:r><w:rPr><w:b/></w:rPr><w:t>Depot Kiosk Audio Hardware &amp; Telematics</w:t></w:r></w:p></w:tc>
        <w:tc><w:p><w:r><w:t>2x Calibrated depot acoustic kiosks (directional noise-cancelling mics, rugged touch tablets, edge compute)</w:t></w:r></w:p></w:tc>
        <w:tc><w:p><w:r><w:t>18,000</w:t></w:r></w:p></w:tc>
      </w:tr>
      <w:tr>
        <w:tc><w:p><w:r><w:rPr><w:b/></w:rPr><w:t>Driver Participant Incentives &amp; Clinical Testing</w:t></w:r></w:p></w:tc>
        <w:tc><w:p><w:r><w:t>Compensation stipends for 150 drivers completing longitudinal calibration and PVT validation trials</w:t></w:r></w:p></w:tc>
        <w:tc><w:p><w:r><w:t>15,000</w:t></w:r></w:p></w:tc>
      </w:tr>
      <w:tr>
        <w:tc><w:p><w:r><w:rPr><w:b/></w:rPr><w:t>Cloud Compute, Edge Inference &amp; Storage</w:t></w:r></w:p></w:tc>
        <w:tc><w:p><w:r><w:t>HIPAA/GDPR-compliant encrypted cloud hosting, model fine-tuning compute, and on-premise edge storage</w:t></w:r></w:p></w:tc>
        <w:tc><w:p><w:r><w:t>8,000</w:t></w:r></w:p></w:tc>
      </w:tr>
      <w:tr>
        <w:tc><w:p><w:r><w:rPr><w:b/></w:rPr><w:t>Open-Access Publication &amp; Dissemination</w:t></w:r></w:p></w:tc>
        <w:tc><w:p><w:r><w:t>High-impact journal publication fees (IEEE/Springer Digital Medicine) and regional stakeholder policy workshop</w:t></w:r></w:p></w:tc>
        <w:tc><w:p><w:r><w:t>9,000</w:t></w:r></w:p></w:tc>
      </w:tr>
      <w:tr>
        <w:tc><w:tcPr><w:shd w:val="clear" w:color="auto" w:fill="F1F5F9"/></w:tcPr><w:p><w:r><w:rPr><w:b/><w:color w:val="003366"/></w:rPr><w:t>Total Grant Budget Requested</w:t></w:r></w:p></w:tc>
        <w:tc><w:tcPr><w:shd w:val="clear" w:color="auto" w:fill="F1F5F9"/></w:tcPr><w:p><w:r><w:rPr><w:b/><w:color w:val="003366"/></w:rPr><w:t>Seed translational grant (12 Months Duration)</w:t></w:r></w:p></w:tc>
        <w:tc><w:tcPr><w:shd w:val="clear" w:color="auto" w:fill="F1F5F9"/></w:tcPr><w:p><w:r><w:rPr><w:b/><w:color w:val="003366"/></w:rPr><w:t>AED 85,000</w:t></w:r></w:p></w:tc>
      </w:tr>
    </w:tbl>
    '''
    doc_parts.append(budget_tbl)

    add_heading("Publications & Academic Foundations Related to the Project", level=2)
    add_bullet("DeVault et al. (USC ICT, 2014)", "Verbal and Nonverbal Indicators of Distress in the DAIC-WOZ Corpus: Demonstrating acoustic pitch flattening (<2.5 semitones) and pause expansion as diagnostic markers in virtual healthcare interviews.")
    add_bullet("Russell, J. A. (1980 / 2021)", "A Circumplex Model of Affect: Core psychological and physiological mapping of continuous emotional states across Valence, Arousal, and Dominance.")
    add_bullet("Williamson et al. (Accident Analysis & Prevention, 2011)", "The link between driver fatigue, cognitive slowing, and heavy vehicle safety in commercial transport networks.")
    add_bullet("Jithendra, A. et al. (Under Review / Prepared Manuscript, 2026)", "Bimodal Affective Acoustic Cross-Validation: An Automated Pre-Trip Architecture for Intelligent Fleet Management and Non-Invasive Fatigue Triage.")

    add_heading("Signatures & Institutional Commitment", level=2)
    sig_tbl = '''
    <w:tbl>
      <w:tblPr>
        <w:tblW w:w="9360" w:type="dxa"/>
        <w:tblBorders>
          <w:top w:val="single" w:sz="6" w:space="0" w:color="CCCCCC"/>
          <w:left w:val="none"/><w:right w:val="none"/>
          <w:bottom w:val="single" w:sz="6" w:space="0" w:color="CCCCCC"/>
          <w:insideH w:val="none"/><w:insideV w:val="none"/>
        </w:tblBorders>
      </w:tblPr>
      <w:tr>
        <w:tc>
          <w:tcPr><w:tcW w:w="4680" w:type="dxa"/></w:tcPr>
          <w:p><w:pPr><w:spacing w:before="120" w:after="80"/></w:pPr><w:r><w:rPr><w:b/></w:rPr><w:t>Applicant Signature:</w:t></w:r></w:p>
          <w:p><w:pPr><w:spacing w:before="60" w:after="40"/></w:pPr><w:r><w:t>_____________________________________________</w:t></w:r></w:p>
          <w:p><w:pPr><w:spacing w:before="40" w:after="40"/></w:pPr><w:r><w:t>Abhay Jithendra (Lead Researcher)</w:t></w:r></w:p>
          <w:p><w:pPr><w:spacing w:before="40" w:after="40"/></w:pPr><w:r><w:t>Date: November 2026</w:t></w:r></w:p>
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
    print(f"Successfully generated DOCX at: {filepath} (size: {os.path.getsize(filepath)} bytes)")

# Generate in both public assets and artifacts directory
os.makedirs("/public/assets/grant", exist_ok=True)
os.makedirs("/.aistudio/artifacts/brain/c0215b16-87e1-45d5-9c9b-1df9e1bb2ef3", exist_ok=True)

create_styled_docx("/public/assets/grant/Thumbay_Research_Grant_LOI_Driver_Safety.docx")
create_styled_docx("/.aistudio/artifacts/brain/c0215b16-87e1-45d5-9c9b-1df9e1bb2ef3/Thumbay_Research_Grant_LOI_Driver_Safety.docx")
