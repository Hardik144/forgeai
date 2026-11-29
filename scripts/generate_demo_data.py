"""Generate clearly labeled synthetic demonstration documents for Demo 1 (HR) and Demo 2 (Procurement)."""

from __future__ import annotations

import csv
from pathlib import Path

import pymupdf as fitz  # PyMuPDF

BASE_DIR = Path(__file__).resolve().parents[1]
DEMO_DIR = BASE_DIR / "demo_data"


def _write_pdf(path: Path, title: str, pages: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    doc = fitz.open()
    for idx, body in enumerate(pages, start=1):
        page = doc.new_page(width=595, height=842)
        header = f"SYNTHETIC DEMONSTRATION DOCUMENT — FORGEAI DEMO\n{title} (Page {idx})\n" + ("=" * 62) + "\n\n"
        text = header + body.strip()
        rect = fitz.Rect(42, 42, 553, 800)
        page.insert_textbox(rect, text, fontsize=10.5, fontname="helv", lineheight=1.35)
    doc.save(path)
    doc.close()


def generate_hr_demo_docs() -> None:
    hr_dir = DEMO_DIR / "hr_assistant"
    hr_dir.mkdir(parents=True, exist_ok=True)

    _write_pdf(
        hr_dir / "hr_leave_policy.pdf",
        "HR Leave Policy (Document ID: HR-POL-01)",
        [
            """1. Annual Earned Leave
Full-time permanent employees accrue 24 working days of paid Annual Earned Leave per calendar year (2.0 days per completed month).
New joiners may utilize accrued annual leave after completing a 90-day probation period.
Up to 10 unused annual leave days may be carried forward to the next calendar year; any balance above 10 days lapses on December 31 unless approved in writing by the Department Head.
Leave requests exceeding 5 consecutive working days require submission at least 14 calendar days in advance via the HR Portal.

2. Sick and Medical Leave
Employees receive 12 paid Sick Leave days per calendar year, credited upfront on January 1.
Absences of 1 to 2 consecutive days require manager notification before 10:00 AM local time.
Sick leave of 3 or more consecutive days requires a registered medical practitioner's fitness certificate uploaded within 48 hours of return to duty.

3. Parental and Bereavement Leave
Primary caregivers are eligible for 26 weeks of paid Maternity/Adoption Leave, and secondary caregivers receive 4 weeks of paid Paternity Leave within 6 months of birth or placement.
Bereavement Leave grants up to 5 paid working days for immediate family members.""",
            """4. Unpaid Leave and Leave Encashment
Unpaid Leave (Loss of Pay) may be approved for up to 30 calendar days only after exhausting Annual Earned Leave balances.
Leave encashment during active employment is not permitted; accumulated annual leave up to 30 days is settled only upon formal separation.
Notice period overlap: Annual leave taken during an employee's resignation notice period extends the last working day on a one-for-one basis unless waived by HR Operations.

5. Scope Exclusion
This document does not contain employee salary bands, bonus structures, payroll tax tables, or confidential individual personnel records.""",
        ],
    )

    _write_pdf(
        hr_dir / "hr_attendance_policy.pdf",
        "HR Attendance & Workplace Regulations Policy (Document ID: HR-POL-02)",
        [
            """1. Standard Working Hours and Core Window
Standard office hours are 09:30 AM to 06:30 PM Monday through Friday (40 productive hours per week plus a 60-minute lunch break).
Flexible arrival is permitted between 08:30 AM and 10:30 AM provided core collaboration hours (10:30 AM to 04:00 PM) are maintained.
Employees must log daily attendance in the biometric or SSO attendance portal before 11:00 AM.

2. Late Arrivals and Half-Day Deductions
Three late arrivals (check-in after 10:30 AM without prior manager approval) within a single calendar month automatically convert into 0.5 day of Annual Earned Leave deduction.
Missing both check-in and check-out logs without a regularization request within 3 working days is treated as unauthorized absence and triggers Loss of Pay.""",
            """3. Hybrid Work and Remote Attendance
Eligible roles may work remotely up to 2 days per week with written manager schedule alignment.
Remote employees must remain reachable on company messaging channels during core hours (10:30 AM to 04:00 PM) and log remote status in the attendance portal.

4. Overtime and Public Holiday Duty
Non-exempt staff required by management to work on an official public holiday (listed in hr_holiday_policy.pdf) receive either 1.5x overtime pay or 1 compensatory off day usable within 60 calendar days.
Workplace regulations require displaying company ID badges inside all office facilities and reporting safety incidents within 24 hours.""",
        ],
    )

    _write_pdf(
        hr_dir / "hr_holiday_policy.pdf",
        "HR Public Holiday Policy 2026 (Document ID: HR-POL-03)",
        [
            """1. Fixed Company Public Holidays (2026)
The company observes 10 mandatory fixed public holidays across all offices in 2026:
- New Year's Day: January 1, 2026 (Thursday)
- Republic Day: January 26, 2026 (Monday)
- Spring Equinox Holiday: March 20, 2026 (Friday)
- International Workers' Day: May 1, 2026 (Friday)
- Mid-Year Company Day: July 3, 2026 (Friday)
- Independence Day: August 15, 2026 (Saturday — observed on August 14, 2026 Friday)
- Autumn Unity Holiday: October 2, 2026 (Friday)
- Festival of Lights Holiday: November 9, 2026 (Monday)
- Thanksgiving Break: November 26, 2026 (Thursday)
- Christmas Day: December 25, 2026 (Friday)

2. Optional Floating Holidays
In addition to the 10 fixed holidays, permanent employees receive 2 Optional Floating Holidays per calendar year, selectable with 7 calendar days' advance notice.
Floating holidays cannot be carried forward past December 31 and cannot be encashed.

3. Sandwich Rule and Weekend Observance
When an employee applies for Annual Earned Leave immediately before and immediately after a fixed public holiday, the public holiday itself is NOT counted as a leave day.
Employees assigned to essential operations on any fixed holiday are governed by the compensatory-off rule in hr_attendance_policy.pdf.""",
        ],
    )


def generate_procurement_demo_docs() -> None:
    proc_dir = DEMO_DIR / "procurement_assistant"
    proc_dir.mkdir(parents=True, exist_ok=True)

    # 1. Ship Spare Parts Catalogue CSV (synthetic)
    csv_path = proc_dir / "ship_spare_parts_catalogue.csv"
    headers = [
        "part_code",
        "part_name",
        "system_category",
        "compatible_engine",
        "material_spec",
        "unit_price_usd",
        "min_order_qty",
        "lead_time_days",
        "preferred_supplier_id",
        "certification_required",
    ]
    rows = [
        ["SP-101", "Main Engine Fuel Injector Valve", "Fuel Injection", "MAN B&W 6S50MC", "Hardened Alloy Steel", "1450", "2", "14", "SUP-01", "Lloyd's Register Type Approved"],
        ["SP-102", "Cylinder Liner Cooling O-Ring Kit", "Cooling System", "MAN B&W 6S50MC", "Viton Fluoroelastomer", "185", "5", "7", "SUP-02", "ISO 9001 Material Cert"],
        ["SP-103", "Turbocharger Cartridge Assembly", "Air & Exhaust", "ABB TPL77-B", "Inconel 718 / Forged Steel", "8900", "1", "28", "SUP-01", "DNV Class Certificate"],
        ["SP-104", "Lube Oil Purifier Bowl Disc Stack", "Lubrication", "Alfa Laval S830", "316L Stainless Steel", "2350", "1", "18", "SUP-03", "ABS Marine Class Cert"],
        ["SP-105", "Auxiliary Generator Piston Ring Set", "Auxiliary Engine", "Wartsila 6L20", "Cast Iron Chrome Plated", "420", "4", "10", "SUP-02", "DNV Class Certificate"],
        ["SP-106", "Sea Water Ballast Pump Mechanical Seal", "Ballast & Bilge", "Shinko KV-250", "Silicon Carbide / EPDM", "610", "2", "9", "SUP-04", "ISO 9001 Material Cert"],
        ["SP-107", "Exhaust Gas Boiler Safety Relief Valve", "Boiler & Steam", "Aalborg OS-TCi", "Bronze / Stainless Trim", "1780", "1", "21", "SUP-03", "Lloyd's Register Type Approved"],
        ["SP-108", "Steering Gear Hydraulic Solenoid Valve", "Deck & Steering", "Rolls-Royce SR642", "Forged Carbon Steel", "940", "2", "12", "SUP-04", "ABS Marine Class Cert"],
        ["SP-109", "Fresh Water Generator Titanium Plate Pack", "Fresh Water", "Alfa Laval JWP-26", "Grade 1 Titanium", "3100", "1", "16", "SUP-03", "DNV Class Certificate"],
        ["SP-110", "Air Compressor High Pressure Valve Plate", "Compressed Air", "Sperre HL2-105", "Tempered Spring Steel", "295", "4", "7", "SUP-02", "ISO 9001 Material Cert"],
        ["SP-111", "Crankcase Oil Mist Detector Sensor", "Safety & Monitoring", "Schaller Visatron VN215", "Anodized Aluminum", "1620", "1", "15", "SUP-05", "MED Wheelmark + DNV"],
        ["SP-112", "Fuel Oil Transfer Gear Pump Rotor", "Fuel Transfer", "IMO ACF 052", "Nitrided Tool Steel", "780", "2", "11", "SUP-01", "ISO 9001 Material Cert"],
        ["SP-113", "Bow Thruster Shaft Lip Seal Ring", "Propulsion", "Kamewa TT2000", "HNBR Marine Elastomer", "1190", "2", "20", "SUP-04", "Lloyd's Register Type Approved"],
        ["SP-114", "Bilge Oily Water Separator Coalescer Filter", "Environmental", "RWO SKIT/S-DEB 2.5", "Borosilicate Microfiber", "340", "6", "6", "SUP-05", "IMO MEPC.107(49) Cert"],
        ["SP-115", "Main Switchboard UVR Trip Coil 230V", "Electrical", "Schneider Masterpact NW", "Copper / Epoxy Encapsulated", "260", "3", "8", "SUP-05", "IEC 60947 Marine Cert"],
        ["SP-116", "Jacket Cooling Thermostatic Mixing Valve", "Cooling System", "AMOT 3BOJC", "Cast Bronze", "1290", "1", "14", "SUP-02", "ABS Marine Class Cert"],
        ["SP-117", "Cargo Hold Hatch Cover Hydraulic Cylinder", "Cargo Handling", "MacGregor HC-400", "Chrome-Plated 42CrMo4", "4650", "1", "30", "SUP-04", "DNV Class Certificate"],
        ["SP-118", "Inert Gas Deck Water Seal Demister Pad", "Tanker Safety", "Wartsila Moss IGS", "904L Stainless Mesh", "1540", "2", "19", "SUP-03", "MED Wheelmark + DNV"],
        ["SP-119", "Auxiliary Boiler Flame Scanner Photocell", "Boiler & Steam", "Honeywell C7027A", "Quartz / Brass Housing", "310", "3", "7", "SUP-05", "ISO 9001 Material Cert"],
        ["SP-120", "Emergency Fire Pump Impeller Bronze", "Fire & Safety", "Desmi NSL125", "Nickel-Aluminum Bronze", "1875", "1", "17", "SUP-01", "MED Wheelmark + Lloyd's"],
    ]
    with csv_path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(headers)
        writer.writerows(rows)

    # 2. Supplier Information PDF
    _write_pdf(
        proc_dir / "supplier_information.pdf",
        "Approved Maritime Spare Parts Supplier Directory (Document ID: PROC-SUP-01)",
        [
            """1. Approved Vendor List (AVL) Overview
All ship spare parts purchases must be routed through verified suppliers listed below. Emergency spot-buys from unlisted vendors require Technical Superintendent and Fleet Procurement Manager dual sign-off.

SUP-01: Nordic Marine Propulsion GmbH (Hamburg, Germany)
- Specialties: Main Engine Fuel Injection, Turbochargers, Fuel Transfer, Fire Pumps.
- Payment Terms: Net 45 days; 2% early payment discount if settled within 10 days.
- Warranty: 18 months from installation or 24 months from delivery, whichever comes first.
- Port Hubs: Hamburg, Rotterdam, Antwerp.

SUP-02: Aegean Seals & Engine Components Ltd. (Piraeus, Greece)
- Specialties: Elastomer O-Rings, Piston Rings, Compressor Valve Plates, Thermostatic Valves.
- Payment Terms: Net 30 days.
- Warranty: 12 months manufacturer defect warranty.
- Port Hubs: Piraeus, Limassol, Suez.""",
            """SUP-03: Straits Thermal & Separation Pte Ltd (Singapore)
- Specialties: Purifier Bowl Assemblies, Titanium Heat Exchanger Plates, Boiler Safety Valves, IGS Demisters.
- Payment Terms: Net 45 days.
- Warranty: 18 months OEM performance warranty.
- Port Hubs: Singapore, Tanjung Pelepas, Busan.

SUP-04: Meridian Hydraulics & Deck Systems B.V. (Rotterdam, Netherlands)
- Specialties: Steering Gear Solenoids, Ballast Pump Seals, Thruster Shaft Seals, Hatch Hydraulic Cylinders.
- Payment Terms: Net 60 days.
- Warranty: 24 months structural and hydraulic seal warranty.
- Port Hubs: Rotterdam, Houston, Fujairah.

SUP-05: Beacon Maritime Automation & Safety Corp. (Busan, South Korea)
- Specialties: Oil Mist Detectors, OWS Coalescer Filters, Marine Switchboard Coils, Boiler Flame Scanners.
- Payment Terms: Net 30 days.
- Warranty: 12 months calibration and electronics warranty.
- Port Hubs: Busan, Shanghai, Singapore.""",
        ],
    )

    # 3. Procurement Policy PDF
    _write_pdf(
        proc_dir / "procurement_policy.pdf",
        "Fleet Marine Procurement Policy (Document ID: PROC-POL-02)",
        [
            """1. Approval Thresholds and Competitive Bidding
- Tier 1 (Up to $2,000 USD total PO value): Approved by Vessel Chief Engineer or Shore Procurement Officer; single AVL quote permitted using ship_spare_parts_catalogue.csv reference pricing.
- Tier 2 ($2,001 to $10,000 USD total PO value): Requires minimum 2 written supplier quotes and approval by the Fleet Technical Superintendent.
- Tier 3 (Above $10,000 USD total PO value): Requires minimum 3 competitive bids and dual sign-off from Fleet Director and Head of Procurement.

2. Class Certification and Traceability
Critical machinery parts (Fuel Injection, Turbochargers, Safety Valves, Propulsion, Fire & Safety) MUST ship with original Class Certificates (DNV, Lloyd's Register, ABS, or MED Wheelmark) matching the certificate requirement in ship_spare_parts_catalogue.csv.
Non-certified counterfeit or grey-market spares are strictly prohibited.""",
            """3. Emergency Vessel-Off-Hire (AOG / Critical Breakdown) Procedure
When a vessel faces imminent off-hire or Port State Control detention, procurement staff may invoke the Emergency Requisition Protocol:
- Competitive bidding is waived up to $25,000 USD with verbal + email confirmation from the Fleet Director.
- Air-freight dispatch must be booked within 12 hours using the nearest port hub listed in supplier_information.pdf.

4. Excluded Information
This policy does not authorize sharing live vessel ERP warehouse stock quantities, crew payroll data, or confidential supplier bank account numbers.""",
        ],
    )


def main() -> None:
    generate_hr_demo_docs()
    generate_procurement_demo_docs()
    print(f"Generated synthetic demo data in {DEMO_DIR}")


if __name__ == "__main__":
    main()
