import zipfile, io, os

def create_natural_docx(filepath):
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
        <w:rFonts w:ascii="Calibri" w:hAnsi="Calibri"/>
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
        ("Title", "Pre-Shift Acoustic Voice Screening for Commercial Drivers: Evaluating Vocal Biomarkers to Detect Driver Fatigue and Prevent Road Traffic Collisions"),
        ("Researcher Name", "Abhay Jithendra"),
        ("Researcher Title", "Student"),
        ("Institution", "BITS Pilani, Dubai Campus"),
        ("Department", "Department of Computer Science"),
        ("Focus Area", "Occupational Health and Preventive Medicine"),
        ("GMU collaborating faculty", "Department of Community Medicine, Gulf Medical University (Faculty in Occupational Medicine and Public Health)"),
        ("Research Aim 1", "Evaluate whether acoustic vocal features, specifically fundamental frequency variability, micro-jitter, and pause duration ratios, can serve as reliable indicators of acute fatigue in commercial drivers."),
        ("Research Aim 2", "Validate a cross-referencing model that identifies deceptive masking, occurring when an impaired driver verbally claims fitness but exhibits objective acoustic signs of vocal fatigue."),
        ("Research Aim 3", "Calibrate a 7-day personal vocal baseline across 150 multicultural drivers in the UAE to eliminate demographic and linguistic bias, accounting for naturally soft-spoken or low-pitched speakers."),
        ("Research Aim 4", "Establish ethical occupational health guidelines ensuring transport operators use screening outcomes strictly for preventive medical rest and hydration rather than punitive wage penalties.")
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
    
    add_field("Title", "Pre-Shift Acoustic Voice Screening for Commercial Drivers: Evaluating Vocal Biomarkers to Detect Driver Fatigue and Prevent Road Traffic Collisions")
    
    add_heading("Layman summary of the project:", level=2)
    add_p(
        "Commercial bus, taxi, and delivery drivers in the UAE work demanding schedules under heavy traffic and intense summer heat. Transportation research indicates that acute sleep deprivation, chronic fatigue, and physical burnout contribute to more than 30 percent of serious road collisions. Currently, transport companies rely on two primary screening mechanisms, both of which have severe limitations. The first is digital sign-in forms on check-in tablets, where drivers routinely confirm they are fit for duty because admitting fatigue would result in lost shift income. The second is in-cabin video telematics, which generates substantial driver resistance due to constant surveillance, frequently triggers false alarms, and only alerts supervisors after microsleep episodes have already commenced on the road.",
        size=21
    )
    add_p(
        "This project proposes a non-invasive, 90-second conversational screening conducted at the morning dispatch desk before vehicle keys are issued. During a brief voice check-in regarding shift readiness, the system passively extracts physical acoustic properties of the driver's voice, including pitch dynamic range, vocal energy, and speech pause ratios. Human vocal fold muscles lose tension under neuromuscular exhaustion, causing speech to flatten and pause durations to lengthen in ways that cannot be consciously masked. When an exhausted driver verbally asserts full fitness, the system detects this acoustic suppression and flags the discrepancy. Drivers identified as fatigued are directed to scheduled rest intervals, hydration, and medical triage rather than punitive disciplinary action.",
        size=21
    )

    add_heading("Introduction:", level=2)
    add_p(
        "Commercial transport operation is an occupationally demanding profession with direct public safety consequences. In the GCC region, commercial drivers frequently manage heavy vehicles over extended split shifts, experiencing circadian disruption and elevated risks of sleep apnea and hypertension. Current transport health governance suffers from a fundamental systemic gap: medical reviews occur annually during license renewals, while daily pre-trip checks rely on self-declaration. Because commercial operators are compensated based on completed trips and shifts, self-declaration introduces strong reporting bias, leading drivers to suppress symptoms of severe exhaustion to protect their income.",
        size=21
    )

    add_heading("Beneficiaries (Stakeholder Impact):", level=2)
    add_bullet("Commercial Drivers", "Provides an objective pre-shift safety net that identifies critical exhaustion before it leads to cardiovascular crises or road collisions, replacing stressful continuous video monitoring with a dignified 90-second voice check.")
    add_bullet("Public Transit Authorities and Transport Companies", "Reduces catastrophic collision liability, equipment damage, insurance premiums, and workforce turnover, directly supporting national targets under the UAE Road Safety Strategy.")
    add_bullet("The Commuting Public", "Enhances public road safety by ensuring drivers operating school buses, passenger coaches, and heavy transport vehicles are cognitively and physiologically alert.")
    add_bullet("Academic and Clinical Researchers at GMU", "Establishes a unique occupational health dataset correlating longitudinal acoustic biomarkers with fatigue indicators across a diverse, multi-ethnic workforce.")

    add_heading("How This Changes the Current Situation:", level=2)
    add_p(
        "Existing commercial road safety practices operate at two unsatisfactory extremes: unverified self-reporting (complete operational blindness) or continuous in-cabin computer vision (intrusive surveillance). Dashcams often experience driver sabotage, cause labor disputes, and only intervene after a dangerous event has started. Our approach shifts the intervention point upstream: replacing continuous in-cabin monitoring with a brief, preventative pre-trip voice audit. By conducting screening before vehicle operation, the system protects driver dignity while ensuring genuine operational safety.",
        size=21
    )

    add_heading("Technology Concept and Ethical Guidelines:", level=2)
    add_p(
        "The screening platform captures 90 seconds of speech audio at 16kHz through a noise-canceling directional microphone at the driver sign-in terminal. It extracts four core acoustic parameters: fundamental frequency (F0), cycle-to-cycle frequency variation (jitter), Root Mean Square volume (dB), and silence pause ratios. To prevent demographic bias, the system builds an individual 7-day baseline for each driver, measuring relative deviations from their personal normal rather than relying on a generalized population average. This ensures that naturally soft-spoken or low-pitched speakers are evaluated equitably.",
        size=21
    )
    add_p(
        "The project is structured under three mandatory ethical guidelines: First, non-punitive triage. Operating protocols require that a flagged check-in results in mandatory rest, hydration, and medical evaluation without wage deduction. Second, data privacy. Raw conversational audio is processed in volatile memory and discarded immediately; only numerical acoustic vectors are retained for longitudinal tracking. Third, clinical oversight. Automated scores serve solely as a safety triage recommendation, with final operational determinations governed by depot supervisors and GMU occupational physicians.",
        size=21
    )

    add_heading("Research question:", level=2)
    add_p(
        "Can a 90-second pre-shift acoustic vocal analysis reliably identify acute neuromuscular fatigue and deceptive masking in commercial drivers, achieving strong clinical correlation with validated fatigue scales across a diverse multicultural workforce?",
        bold=True, size=21, color="1E3A8A"
    )

    add_heading("Objectives:", level=2)
    add_bullet("Objective 1 (Acoustic Baseline Mapping)", "Establish normative distributions for pitch variability, micro-jitter, and pause duration ratios across 150 commercial drivers representing diverse linguistic backgrounds (Arabic, Urdu, Hindi, Tagalog, and English).")
    add_bullet("Objective 2 (Clinical Correlation)", "Correlate automated vocal fatigue scores against established medical benchmarks, including the Karolinska Sleepiness Scale (KSS) and Psychomotor Vigilance Task (PVT) reaction times.")
    add_bullet("Objective 3 (Deception and Masking Identification)", "Evaluate the accuracy of the bimodal congruence engine in detecting drivers who verbally claim full readiness while displaying acoustic vocal suppression.")
    add_bullet("Objective 4 (Operational Field Deployment)", "Conduct a 6-month live pilot across two dispatch stations with a licensed UAE transport partner, evaluating driver compliance, false alarm rates, and operational feasibility.")

    add_heading("Research impact:", level=2)
    add_p(
        "Scientifically, this study translates laboratory-derived acoustic biomarkers into real-world occupational health environments. For the UAE, it provides an scalable technological pathway toward zero-fatality transit goals. For Gulf Medical University, it demonstrates digital health innovation in preventive occupational medicine, establishing a clinical methodology that can extend to screening respiratory conditions, neurological fatigue, and mental health in the community.",
        size=21
    )

    add_heading("Outline of the methods:", level=2)
    add_p(
        "Phase 1 (Months 1 to 3): Institutional Ethics Approval and Cohort Enrollment. Obtain ethical clearance through the Gulf Medical University Institutional Review Board (IRB). Partner with a commercial transport operator to enroll 150 volunteer drivers with full informed consent, establishing their 7-day individual acoustic baselines.",
        size=20
    )
    add_p(
        "Phase 2 (Months 4 to 8): Depot Deployment and Clinical Data Collection. Set up two dedicated voice check-in terminals at the central dispatch depot. Drivers perform daily 90-second voice checks during sign-in. Weekly validation sessions will cross-check vocal scores against 3-minute PVT screen reaction tests and KSS questionnaires.",
        size=20
    )
    add_p(
        "Phase 3 (Months 9 to 12): Statistical Analysis and Occupational Health Policy Formulation. Analyze diagnostic sensitivity, specificity, and demographic fairness in collaboration with GMU Community Medicine faculty. Publish findings in a peer-reviewed digital health journal and submit an operational guidelines document to UAE transit authorities.",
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
        <w:tc><w:tcPr><w:tcW w:w="4200" w:type="dxa"/><w:shd w:val="clear" w:color="auto" w:fill="1E3A8A"/></w:tcPr><w:p><w:r><w:rPr><w:b/><w:sz w:val="20"/><w:color w:val="FFFFFF"/></w:rPr><w:t>Category</w:t></w:r></w:p></w:tc>
        <w:tc><w:tcPr><w:tcW w:w="3760" w:type="dxa"/><w:shd w:val="clear" w:color="auto" w:fill="1E3A8A"/></w:tcPr><w:p><w:r><w:rPr><w:b/><w:sz w:val="20"/><w:color w:val="FFFFFF"/></w:rPr><w:t>Justification and Description</w:t></w:r></w:p></w:tc>
        <w:tc><w:tcPr><w:tcW w:w="1400" w:type="dxa"/><w:shd w:val="clear" w:color="auto" w:fill="1E3A8A"/></w:tcPr><w:p><w:r><w:rPr><w:b/><w:sz w:val="20"/><w:color w:val="FFFFFF"/></w:rPr><w:t>Amount (AED)</w:t></w:r></w:p></w:tc>
      </w:tr>
      <w:tr>
        <w:tc><w:p><w:r><w:rPr><w:b/></w:rPr><w:t>Clinical and Research Personnel</w:t></w:r></w:p></w:tc>
        <w:tc><w:p><w:r><w:t>GMU occupational physician oversight and research assistant support for participant onboarding and testing</w:t></w:r></w:p></w:tc>
        <w:tc><w:p><w:r><w:t>35,000</w:t></w:r></w:p></w:tc>
      </w:tr>
      <w:tr>
        <w:tc><w:p><w:r><w:rPr><w:b/></w:rPr><w:t>Dispatch Audio Terminals and Hardware</w:t></w:r></w:p></w:tc>
        <w:tc><w:p><w:r><w:t>Two industrial touchscreen terminals equipped with directional noise-canceling microphones</w:t></w:r></w:p></w:tc>
        <w:tc><w:p><w:r><w:t>18,000</w:t></w:r></w:p></w:tc>
      </w:tr>
      <w:tr>
        <w:tc><w:p><w:r><w:rPr><w:b/></w:rPr><w:t>Driver Participant Incentives</w:t></w:r></w:p></w:tc>
        <w:tc><w:p><w:r><w:t>Modest travel and participation stipends for 150 drivers completing weekly clinical validation sessions</w:t></w:r></w:p></w:tc>
        <w:tc><w:p><w:r><w:t>15,000</w:t></w:r></w:p></w:tc>
      </w:tr>
      <w:tr>
        <w:tc><w:p><w:r><w:rPr><w:b/></w:rPr><w:t>Secure Cloud Infrastructure</w:t></w:r></w:p></w:tc>
        <w:tc><w:p><w:r><w:t>Encrypted, HIPAA-compliant server hosting for acoustic feature storage and model inference</w:t></w:r></w:p></w:tc>
        <w:tc><w:p><w:r><w:t>8,000</w:t></w:r></w:p></w:tc>
      </w:tr>
      <w:tr>
        <w:tc><w:p><w:r><w:rPr><w:b/></w:rPr><w:t>Dissemination and Stakeholder Reporting</w:t></w:r></w:p></w:tc>
        <w:tc><w:p><w:r><w:t>Peer-reviewed open-access publication fees and presentation of findings to UAE transport safety directors</w:t></w:r></w:p></w:tc>
        <w:tc><w:p><w:r><w:t>9,000</w:t></w:r></w:p></w:tc>
      </w:tr>
      <w:tr>
        <w:tc><w:tcPr><w:shd w:val="clear" w:color="auto" w:fill="F3F4F6"/></w:tcPr><w:p><w:r><w:rPr><w:b/><w:color w:val="1E3A8A"/></w:rPr><w:t>Total Grant Funding Requested</w:t></w:r></w:p></w:tc>
        <w:tc><w:tcPr><w:shd w:val="clear" w:color="auto" w:fill="F3F4F6"/></w:tcPr><w:p><w:r><w:rPr><w:b/><w:color w:val="1E3A8A"/></w:rPr><w:t>12-Month Seed Translational Research Project</w:t></w:r></w:p></w:tc>
        <w:tc><w:tcPr><w:shd w:val="clear" w:color="auto" w:fill="F3F4F6"/></w:tcPr><w:p><w:r><w:rPr><w:b/><w:color w:val="1E3A8A"/></w:rPr><w:t>AED 85,000</w:t></w:r></w:p></w:tc>
      </w:tr>
    </w:tbl>
    '''
    doc_parts.append(budget_tbl)

    add_heading("Publications related to the project:", level=2)
    add_bullet("DeVault et al. (USC ICT, 2014)", "Verbal and Nonverbal Indicators of Distress in the DAIC-WOZ Corpus: Demonstrating acoustic pitch flattening and pause expansion as diagnostic markers in healthcare dialogues.")
    add_bullet("Williamson et al. (Accident Analysis and Prevention, 2011)", "Driver fatigue: A comprehensive assessment of cognitive slowing, reaction delays, and safety risks in heavy vehicle operations.")
    add_bullet("Jithendra, A. (2026, Prepared Paper)", "Pre-Shift Acoustic Voice Screening for Commercial Driver Readiness: System Architecture and Pilot Validation Results.")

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
    print(f"Generated natural vocabulary docx at: {filepath} ({os.path.getsize(filepath)} bytes)")

create_natural_docx("public/assets/grant/Thumbay_Research_Grant_LOI_Driver_Safety.docx")
create_natural_docx("/.aistudio/artifacts/brain/c0215b16-87e1-45d5-9c9b-1df9e1bb2ef3/Thumbay_Research_Grant_LOI_Driver_Safety.docx")
