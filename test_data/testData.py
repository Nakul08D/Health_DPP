# ======================= Context for Reveleer_837_institutional.j2 =======================

context_Reveleer_837I = {
    # -------------------------------- ISA -------------------------------
    "isa": {
        "usage": "R",
        "sender_id": "SENDER123456789",
        "receiver_id": "RECEIVER1234567",
        "date": "240605",   # YYMMDD
        "time": "1530",     # HHMM (local)
        "control_number": 1,
        "usage_indicator": "P"
    },

    # -------------------------------- GS --------------------------------
    "gs": {
        "usage": "R",
        "sender_code": "SENDER1234567",
        "receiver_code": "RECEIVER1234",
        "date": "20240605",  # YYYYMMDD
        "time": "1530",      # HHMM
        "control_number": "1"
    },

    # -------------------------------- ST --------------------------------
    "st": {
        "usage": "R",
        "control_number": 1
    },

    # -------------------------------- BHT -------------------------------
    "bht": {
        "usage": "R",
        "reference_id": "REF12345",
        "date": "20240605",  # YYYYMMDD
        "time": "1530"       # HHMM
    },

    # ------------------------- 1000A Submitter -------------------------
    "submitter": {
        "usage_nm1": "R",
        "usage_n3": "R",
        "usage_n4": "R",
        "usage_per": "R",
        "name": "ACME Health Corp",
        "id": "1234567890",             # Submitter ID
        "address_line1": "123 Main Street",
        "address_line2": "Suite 100",
        "city": "New York",
        "state": "NY",
        "postal_code": "10001",
        "contact_name": "Jane Doe",
        "contact_phone": "2125551234"
    },

    # ------------------------- 1000B Receiver --------------------------
    "receiver": {
        "usage_nm1": "R",
        "usage_n3": "R",
        "usage_n4": "R",
        "usage_per": "R",
        "name": "Payer Corp",
        "id": "0987654321",
        "address_line1": "456 Elm Street",
        "address_line2": "",
        "city": "Stamford",
        "state": "CT",
        "postal_code": "06902",
        "contact_name": "John Smith",
        "contact_phone": "2035559876"
    },

    # --------------------- 2000A HL & PRV ------------------------------
    "hl_2000a": {
        "usage": "R",
        "id": "1",
        "parent_id": ""                 # Blank → HL*1**20*1~
    },
    "prv_2000a": {
        "usage": "R",
        "specialty_code": "261QN0400X"   # Institutional billing provider taxonomy
    },

    # ------------- 2010AA Billing Provider (NM1 → N3 → N4 → PER → REF?) ----
    "billing_provider": {
        "usage_nm1": "R",
        "usage_n3": "R",
        "usage_n4": "R",
        "usage_per": "R",
        "usage_ref": "W",
        "name": "University Hospital",
        "npi": "1122334455",
        "address_line1": "500 Health Ave",
        "address_line2": "",
        "city": "Los Angeles",
        "state": "CA",
        "postal_code": "90001",
        "contact_name": "Emily Clark",
        "contact_phone": "3105557788",
        "ref_qualifier": "EI",          # Employer ID qualifier
        "ref_id": "123456789"
    },

    # --------------------- 2000B HL & SBR ------------------------------
    "hl_2000b": {
        "usage": "R",
        "id": "2",
        "parent_id": "1"
    },
    "sbr": {
        "usage": "R",
        "payer_sequence": "P",
        "relationship_code": "18",       # Self
        "group_number": "GRP54321",
        "policy_code": "",
        "plan_code": "",
        "insurance_type": "MB",          # Medicare Part B
        "cob_code": "N"
    },

    # ---------- 2010BA Subscriber (NM1 → N3 → N4 → DMG → REF?) -----------
    "subscriber_name": {
        "usage": "R",
        "last": "Doe",
        "first": "John",
        "middle": "",
        "id": "D123456789"
    },
    "subscriber_address": {
        "usage": "R",
        "line1": "12 Pine Road",          # Changed to “line1”/“line2”
        "line2": ""
    },
    "subscriber_location": {
        "usage": "R",
        "city": "Chicago",
        "state": "IL",
        "postal_code": "60601"
    },
    "subscriber_dmg": {
        "usage": "R",
        "dob": "19800101",                 # YYYYMMDD
        "gender": "M"
    },
    "subscriber_ref": {
        "usage": "W",
        "qualifier": "SY",                 # Member secondary ID
        "id": "SUB12345"
    },

    # ---------- 2010BB Payer (NM1 → N3 → N4 → PER → REF?) ------------
    "payer_name": {
        "usage_nm1": "R",
        "usage_n3": "N/U",
        "usage_n4": "N/U",
        "usage_per": "N/U",
        "usage_ref": "N/U",
        "name": "ABC Insurance Co",
        "id": "1112223334"
    },
    "payer_address": {
        "usage_n3": "N/U",
        "address_line1": "",
        "address_line2": ""
    },
    "payer_location": {
        "usage_n4": "N/U",
        "city": "",
        "state": "",
        "postal_code": ""
    },
    "payer_per": {
        "usage": "N/U",
        "name": "",
        "phone": ""
    },
    "payer_ref": {
        "usage": "N/U",
        "qualifier": "",
        "id": ""
    },

    # ---------------- 2010BC: PATIENT (HL → PAT → NM1 → N3 → N4 → DMG → REF?) ----------------
    "hl_2000c": {
        "usage": "R",
        "id": "3",
        "parent_id": "2"
    },
    "pat": {
        "usage": "R",
        "patient_relationship": "19",     # Spouse
        "patient_group_number": "",
        "medical_record_number": "MRN987654"
    },
    "patient_nm1": {
        "usage": "R",
        "last": "Smith",
        "first": "Jane",
        "middle": "",
        "id": "P987654321"                 # Patient Control Number
    },
    "patient_n3": {
        "usage": "R",
        "address_line1": "200 Oak Blvd",   # “address_line1”/“address_line2”
        "address_line2": "Apt 5B"
    },
    "patient_n4": {
        "usage": "R",
        "city": "Houston",
        "state": "TX",
        "postal_code": "77002"
    },
    "patient_dmg": {
        "usage": "R",
        "dob": "19850115",                 # YYYYMMDD
        "gender": "F"
    },
    "patient_ref": {
        "usage": "W",
        "qualifier": "D9",                 # Claim Office Incident Number
        "id": "INC123456"
    },

    # -------------------- 2010BD: SERVICE FACILITY LOCATION --------------------
    "service_facility_nm1": {
        "usage": "W",
        "name": "Regional Hospital",
        "npi": "2233445566"
    },
    "service_facility_prv": {
        "usage": "W",
        "code": "PE",
        "specialty": "261QF0400X"
    },
    "service_facility_ref": {
        "usage": "W",
        "id": "FACSV123"
    },
    "service_facility_per": {
        "usage": "W",
        "name": "Facility Contact",
        "phone": "7135552233"
    },

    # --------------------- 2010BE: BILLING FACILITY ---------------------
    "billing_facility_nm1": {
        "usage": "W",
        "name": "Central Billing Office",
        "npi": "3344556677"
    },
    "billing_facility_prv": {
        "usage": "W",
        "code": "ZZ",
        "specialty": "ZZZZZZZZZZ"
    },
    "billing_facility_ref": {
        "usage": "W",
        "id": "BILLFAC987"
    },

    # ==================== 2300 Claim Info (CLM → DTP → REF → AMT → QTY → CRC → HI → NTE → PWK) ===================
    "claim": {
        "clm": {
            "usage": "R",
            "claim_number": "I0000001",
            "total_charge_amount": "2500.00",
            "filing_indicator": "CI",
            "facility_code": "11",            # e.g., hospital facility code
            "patient_status": "30",            # e.g., patient discharge code
            "type_of_bill": "0131",            # e.g., inpatient hospital
            "frequency_code": "1",
            "covered_days": "05",
            "noncovered_days": "00",
            "dlv": "Y",
            "provider_related_billing": "Y",
            "assignment_ind": "A",
            "release_of_info_code": "Y",
            "preventive_indicator": "N"
        },
        "dtp_from": {
            "usage": "R",
            "from_date": "20240501",
            "to_date": "20240505"
        },
        "ref_prior": {
            "usage": "W",
            "id": "PRIORCLM123"
        },
        "amt": {
            "usage": "W",
            "amount": "150.00"
        },
        "qty": {
            "usage": "W",
            "units": "3"
        },
        "crc": {
            "usage": "W",
            "category": "07",
            "code": "ZZZ"
        },
        "hi": {
            "usage": "W",
            "pointer": "BJ"
        },
        "nte": {
            "usage": "W",
            "code": "ADD",
            "text": "Patient had additional procedures."
        },
        "pwk": {
            "usage": "W",
            "report_type_code": "PU",
            "control_number": "PWK12345"
        },

        # ----- 2310A Referring Provider (NM1 → PRV → REF → PER) -----
        "referring_nm1": {
            "usage": "W",
            "last": "Adams",
            "first": "Robert",
            "middle": "",
            "prefix": "Dr",
            "suffix": "",
            "npi": "4455667788"
        },
        "referring_prv": {
            "usage": "W",
            "specialty": "207RR0500X"         # Referring specialty code
        },
        "referring_ref": {
            "usage": "W",
            "id": "REFPROV123"
        },
        "referring_per": {
            "usage": "W",
            "name": "Ref Contact",
            "phone": "7135559988"
        },

        # ----- 2310B Attending Provider (NM1 → PRV → REF → PER) -----
        "attending_nm1": {
            "usage": "W",
            "last": "Lee",
            "first": "Michael",
            "middle": "",
            "prefix": "Dr",
            "suffix": "",
            "npi": "5566778899"
        },
        "attending_prv": {
            "usage": "W",
            "specialty": "207RC0000X"         # Attending specialty code
        },
        "attending_ref": {
            "usage": "W",
            "id": "ATTEND123"
        },
        "attending_per": {
            "usage": "W",
            "name": "Attend Contact",
            "phone": "7135553344"
        },

        # ----- 2310C Operational Facility (NM1 → N3 → N4 → REF) -----
        "oper_facility_nm1": {
            "usage": "W",
            "name": "City Health Clinic",
            "npi": "6677889900"
        },
        "oper_facility_n3": {
            "usage": "W",
            "address_line1": "400 Wellness Rd",
            "address_line2": ""
        },
        "oper_facility_n4": {
            "usage": "W",
            "city": "Dallas",
            "state": "TX",
            "postal_code": "75202"
        },
        "oper_facility_ref": {
            "usage": "W",
            "id": "OPFAC123"
        },

        # ----- 2310D Service Facility (NM1 → PRV → REF → PER) -----
        "service_facility_nm1": {
            "usage": "W",
            "name": "Regional Hospital",
            "npi": "7788990011"
        },
        "service_facility_prv": {
            "usage": "W",
            "code": "PE",
            "specialty": "261QF0400X"
        },
        "service_facility_ref": {
            "usage": "W",
            "id": "SVFAC456"
        },
        "service_facility_per": {
            "usage": "W",
            "name": "Service Contact",
            "phone": "2145556677"
        },

        # ----- 2310E Supervising Provider (NM1 → PRV → REF → PER) -----
        "sup_nm1": {
            "usage": "W",
            "last": "Brown",
            "first": "Alice",
            "middle": "",
            "prefix": "Dr",
            "suffix": "",
            "npi": "8899001122"
        },
        "sup_prv": {
            "usage": "W",
            "specialty": "207Q00000X"
        },
        "sup_ref": {
            "usage": "W",
            "id": "SUPPROV789"
        },
        "sup_per": {
            "usage": "W",
            "name": "Sup Contact",
            "phone": "2145558899"
        },

        # ==== LOOP 2410: AMBULANCE PICKUP (NM1 → N3 → N4 → REF) ====
        "amb_pickup_nm1": {
            "usage": "W",
            "name": "Ambulance Co. One",
            "npi": "6667778889"
        },
        "amb_pickup_n3": {
            "usage": "W",
            "address_line1": "100 Rescue Blvd",
            "address_line2": ""
        },
        "amb_pickup_n4": {
            "usage": "W",
            "city": "Dallas",
            "state": "TX",
            "postal_code": "75201"
        },
        "amb_pickup_ref": {
            "usage": "W",
            "id": "AMBPKUP123"
        },

        # ==== LOOP 2420: AMBULANCE DROPOFF (NM1 → N3 → N4 → REF) ====
        "amb_dropoff_nm1": {
            "usage": "W",
            "name": "Ambulance Co. Two",
            "npi": "7778889990"
        },
        "amb_dropoff_n3": {
            "usage": "W",
            "address_line1": "200 Station Ave",
            "address_line2": ""
        },
        "amb_dropoff_n4": {
            "usage": "W",
            "city": "Fort Worth",
            "state": "TX",
            "postal_code": "76102"
        },
        "amb_dropoff_ref": {
            "usage": "W",
            "id": "AMBDROP456"
        },

        # ===== LOOP 2400: SERVICE LINE (LX → SV2 → REF → DTP → SVD → CAS → AMT → CRC) =====
        "services": [
            {
                "lx": {
                    "usage": "R",
                    "assigned_number": "1"
                },
                "sv2": {
                    "usage": "R",
                    "revenue_code": "0250",
                    "charge_amount": "1200.00",
                    "unit_count": "2",
                    "rate": "",
                    "facility_code": "11",
                    "service_type_code": "030"
                },
                "ref": {
                    "usage": "W",
                    "id": "LINEREF001"
                },
                "dtp": {
                    "usage": "R",
                    "date": "20240502"
                },
                "svd": {
                    "usage": "W",
                    "paid_amount": "1000.00",
                    "submitted_charge": "1200.00",
                    "line_number": "1"
                },
                "cas": {
                    "usage": "W",
                    "group_code": "OA",
                    "reason_code": "45",
                    "amount": "50.00"
                },
                "amt": {
                    "usage": "W",
                    "qualifier": "B6",
                    "amount": "150.00"
                },
                "crc": {
                    "usage": "W",
                    "category": "77",
                    "code": "ZZZ"
                }
            }
            # …add more service‐line dicts here if needed…
        ]
    },

    # ---------------- 2320 Other Payer (SBR → PAT → REF → DTP → AMT → CAS) ----------------
    "other_payer": {
        "sbr": {
            "usage": "W",
            "payer_sequence": "S",
            "relationship": "18",
            "group_number": "GRPOP543",
            "policy_code": "",
            "plan_code": "",
            "insurance_type": "MC",      # Medicaid
            "cob_code": "Y"
        },
        "pat": {
            "usage": "W",
            "relationship": "18",
            "filing_indicator": "CI"
        },
        "ref": {
            "usage": "W",
            "id": "OPPAYER321"
        },
        "dtp": {
            "usage": "W",
            "date": "20240501"
        },
        "amt": {
            "usage": "W",
            "amount": "100.00"
        },
        "cas": {
            "usage": "W",
            "group_code": "PR",
            "reason_code": "A1",
            "amount": "25.00"
        }
    },

    # ---------------------------- SE / GE / IEA -----------------------------
    "se": {
        "usage": "R",
        "segment_count": "95"   # compute exact count in rendering code
    },
    "ge": {
        "usage": "R",
        "control_number": "1"
    },
    "iea": {
        "usage": "R"
        # uses ISA.control_number automatically
    }
}

# ======================= Context for Reveleer_837_professional.j2 =======================

context_Reveleer_837P = {
# -------------------------------- ISA -------------------------------
"isa": {
    "usage": "R",
    "sender_id": "SENDER123456789",
    "receiver_id": "RECEIVER1234567",
    "date": "240605",
    "time": "1530",
    "control_number": 1,
    "usage_indicator": "P"
},

# -------------------------------- GS --------------------------------
"gs": {
    "usage": "R",
    "sender_code": "SENDER1234567",
    "receiver_code": "RECEIVER1234",
    "date": "20240605",
    "time": "1530",
    "control_number": "1"
},

# -------------------------------- ST --------------------------------
"st": {
    "usage": "R",
    "control_number": 1
},

# -------------------------------- BHT -------------------------------
"bht": {
    "usage": "R",
    "reference_id": "REF12345",
    "date": "20240605",
    "time": "1530"
},

# ------------------------- 1000A Submitter -------------------------
"submitter": {
    "usage_nm1": "R",
    "usage_n3": "R",
    "usage_n4": "R",
    "usage_per": "R",
    "name": "ACME Health Corp",
    "id": "1234567890",
    "address_line1": "123 Main Street",
    "address_line2": "Suite 100",
    "city": "New York",
    "state": "NY",
    "postal_code": "10001",
    "contact_name": "Jane Doe",
    "contact_phone": "2125551234"
},

# ------------------------- 1000B Receiver --------------------------
"receiver": {
    "usage_nm1": "R",
    "usage_n3": "R",
    "usage_n4": "R",
    "usage_per": "R",
    "name": "Payer Corp",
    "id": "0987654321",
    "address_line1": "456 Elm Street",
    "address_line2": "",
    "city": "Stamford",
    "state": "CT",
    "postal_code": "06902",
    "contact_name": "John Smith",
    "contact_phone": "2035559876"
},

# --------------------- 2000A HL & PRV ------------------------------
"hl_2000a": {
    "usage": "R",
    "id": "1",
    "parent_id": ""
},
"prv_2000a": {
    "usage": "R",
    "specialty_code": "207Q00000X"
},

# ------------- 2010AA Billing Provider NM1 → N3 → N4 → PER → REF? ----
"billing_provider": {
    "usage_nm1": "R",
    "usage_n3": "R",
    "usage_n4": "R",
    "usage_per": "R",
    "usage_ref": "W",
    "name": "Dr. John Doe",
    "npi": "9876543210",
    "address_line1": "789 Oak Blvd",
    "address_line2": "",
    "city": "Boston",
    "state": "MA",
    "postal_code": "02110",
    "contact_name": "Lisa Ray",
    "contact_phone": "6175551122",
    "ref_qualifier": "EI",
    "ref_id": "EID12345"
},

# --------------------- 2000B HL & SBR ------------------------------
"hl_2000b": {
    "usage": "R",
    "id": "2",
    "parent_id": "1"
},
"sbr": {
    "usage": "R",
    "payer_sequence": "P",
    "relationship_code": "18",
    "group_number": "GRP12345",
    "policy_code": "",
    "plan_code": "",
    "insurance_type": "CI",
    "cob_code": "N"
},

# ---------- 2010BA Subscriber NM1 → N3 → N4 → DMG → REF? -----------
"subscriber_name": {
    "usage": "R",
    "last": "Doe",
    "first": "John",
    "middle": "",
    "id": "D123456789"
},
"subscriber_address": {
    "usage": "R",
    "line1": "12 Pine Road",
    "line2": ""
},
"subscriber_location": {
    "usage": "R",
    "city": "Chicago",
    "state": "IL",
    "postal_code": "60601"
},
"subscriber_dmg": {
    "usage": "R",
    "dob": "19800101",
    "gender": "M"
},
"subscriber_ref": {
    "usage": "W",
    "qualifier": "SY",
    "id": "SUB12345"
},

# ---------- 2010BB Payer NM1 → N3 → N4 → PER → REF? ------------
"payer_name": {
    "usage_nm1": "R",
    "usage_n3": "N/U",
    "usage_n4": "N/U",
    "usage_per": "N/U",
    "usage_ref": "N/U",
    "name": "ABC Insurance Co",
    "id": "1112223334"
},
"payer_address": {
    "usage_n3": "N/U",
    "line1": "",
    "line2": ""
},
"payer_location": {
    "usage_n4": "N/U",
    "city": "",
    "state": "",
    "postal_code": ""
},
"payer_per": {
    "usage": "N/U",
    "name": "",
    "phone": ""
},
"payer_ref": {
    "usage": "N/U",
    "qualifier": "",
    "id": ""
},

# --------------------------- OTHER PAYER (2320) -----------------------------
"other_payer": {
    "sbr": {
        "usage": "W",
        "payer_sequence": "S",
        "relationship": "18",
        "group_number": "GRPOP123",
        "policy_code": "",
        "plan_code": "",
        "insurance_type": "MB",
        "cob_code": "Y"
    },
    "pat": {
        "usage": "W",
        "relationship": "18",
        "filing_indicator": "CI"
    },
    "ref": {
        "usage": "W",
        "id": "OPREF123"
    },
    "dtp": {
        "usage": "W",
        "date": "20240601"
    },
    "amt": {
        "usage": "W",
        "amount": "50.00"
    },
    "cas": {
        "usage": "W",
        "group_code": "PR",
        "reason_code": "2",
        "amount": "30.00"
    }
},

# =============== 2300 Claim Info (CLM → DTP → REF → AMT → QTY → CRC → HI → NTE → PWK) ===============
"claim": {
    "clm": {
        "usage": "R",
        "claim_number": "P0000001",
        "total_charge_amount": "150.00",
        "filing_indicator": "CI",
        "service_type_code": "1",
        "provider_indicator": "1",
        "drg_code": "",
        "patient_status": "30",
        "release_of_info_code": "Y",
        "assignment_ind": "A",
        "benefit_assignment_certification_ind": "Y",
        "dollar_amount_qualifier": "Y"
    },
    "dtp_from": {
        "usage": "R",
        "from_date": "20240601",
        "to_date": "20240601"
    },
    "ref_prior": {
        "usage": "W",
        "id": "REFPRIOR123"
    },
    "amt": {
        "usage": "W",
        "amount": "20.00"
    },
    "qty": {
        "usage": "W",
        "units": "1"
    },
    "crc": {
        "usage": "W",
        "category": "02",
        "code": "ABCD"
    },
    "hi": {
        "usage": "W",
        "pointer": "ABK"
    },
    "nte": {
        "usage": "W",
        "code": "ADD",
        "text": "Additional claim note."
    },
    "pwk": {
        "usage": "W",
        "report_type_code": "PE",
        "control_number": "PWK0001"
    },

    # ----- 2310A Rendering Provider (NM1 → PRV → REF → PER) -----
    "render_nm1": {
        "usage": "R",
        "last": "Smith",
        "first": "Jane",
        "middle": "",
        "prefix": "Dr",
        "suffix": "",
        "npi": "2223334445"
    },
    "render_prv": {
        "usage": "R",
        "code": "PE",
        "specialty": "207R00000X"
    },
    "render_ref": {
        "usage": "W",
        "id": "RN123456"
    },
    "render_per": {
        "usage": "W",
        "name": "Office Contact",
        "phone": "3125553344"
    },

    # ----- 2310B Service Facility (NM1 → PRV → REF → PER) -----
    "facility_nm1": {
        "usage": "W",
        "name": "City Clinic",
        "npi": "3334445556"
    },
    "facility_prv": {
        "usage": "W",
        "code": "PE",
        "specialty": "261QP0800X"
    },
    "facility_ref": {
        "usage": "W",
        "id": "FC123456"
    },
    "facility_per": {
        "usage": "W",
        "name": "Facility Contact",
        "phone": "3125557788"
    },

    # ----- 2310C Service Rendering (NM1 → PRV → REF → PER) -----
    "srv_nm1": {
        "usage": "W",
        "last": "Jones",
        "first": "Mark",
        "middle": "",
        "prefix": "Dr",
        "suffix": "",
        "npi": "4445556667"
    },
    "srv_prv": {
        "usage": "W",
        "code": "PE",
        "specialty": "207Q00000X"
    },
    "srv_ref": {
        "usage": "W",
        "id": "SR123456"
    },
    "srv_per": {
        "usage": "W",
        "name": "Srv Contact",
        "phone": "3125559977"
    },

    # ------- 2400 Service Lines (LX → SV1 → REF → DTP → SVD → CAS → AMT → CRC) ---
    "services": [
        {
            "lx": {
                "usage": "R",
                "assigned_number": "1"
            },
            "sv1": {
                "usage": "R",
                "procedure_code": "99213",
                "procedure_modifier": "",
                "charge_amount": "80.00",
                "unit_count": "1",
                "facility_code": "11",
                "service_type_code": "CP",
                "diagnosis_pointer": "1"
            },
            "ref": {
                "usage": "W",
                "id": "LF0001"
            },
            "dtp": {
                "usage": "R",
                "date": "20240601"
            },
            "svd": {
                "usage": "W",
                "paid_amount": "70.00",
                "submitted_charge": "80.00",
                "procedure_code": "99213",
                "unit_count": "1"
            },
            "cas": {
                "usage": "W",
                "group_code": "PR",
                "reason_code": "1",
                "amount": "5.00"
            },
            "amt": {
                "usage": "W",
                "qualifier": "B6",
                "amount": "10.00"
            },
            "crc": {
                "usage": "W",
                "category": "02",
                "code": "XYZ"
            }
        }
        # …add more service‐line dicts here if needed…
    ],

    # ==== 2410: Supervising Provider (NM1 → PRV → REF → PER) ====
    "sup_nm1": {
        "usage": "W",
        "last": "Brown",
        "first": "Alice",
        "middle": "",
        "prefix": "Dr",
        "suffix": "",
        "npi": "5556667778"
    },
    "sup_prv": {
        "usage": "W",
        "code": "PE",
        "specialty": "207Q00000X"
    },
    "sup_ref": {
        "usage": "W",
        "id": "SRVREF123"
    },
    "sup_per": {
        "usage": "W",
        "name": "Supervising Contact",
        "phone": "3125558899"
    },

    # ==== 2420: Ambulance Pickup (NM1 → N3 → N4 → REF) ====
    "amb_pickup_nm1": {
        "usage": "W",
        "name": "Ambulance Co. One",
        "npi": "6667778889"
    },
    "amb_pickup_n3": {
        "usage": "W",
        "address_line1": "100 Rescue Blvd",
        "address_line2": ""
    },
    "amb_pickup_n4": {
        "usage": "W",
        "city": "Dallas",
        "state": "TX",
        "postal_code": "75201"
    },
    "amb_pickup_ref": {
        "usage": "W",
        "id": "AMBPKUP123"
    },

    # ==== 2430: Ambulance Drop‐off (NM1 → N3 → N4 → REF) ====
    "amb_dropoff_nm1": {
        "usage": "W",
        "name": "Ambulance Co. Two",
        "npi": "7778889990"
    },
    "amb_dropoff_n3": {
        "usage": "W",
        "address_line1": "200 Station Ave",
        "address_line2": ""
    },
    "amb_dropoff_n4": {
        "usage": "W",
        "city": "Fort Worth",
        "state": "TX",
        "postal_code": "76102"
    },
    "amb_dropoff_ref": {
        "usage": "W",
        "id": "AMBDROP456"
    }
},

# ---------------------------- SE / GE / IEA -----------------------------
"se": {
    "usage": "R",
    "segment_count": "73"  # compute exact count in rendering code
},
"ge": {
    "usage": "R",
    "control_number": "1"
},
"iea": {
    "usage": "R"
    # uses ISA.control_number automatically
}
}

# ======================= Context for MedWatch_834.j2 =======================
context_Medwatch = {
"isa": {
    "control_number":    "000000905",
    "sender_id":         "SENDER123456789",
    "receiver_id":       "RECEIV987654321"
},
"date":       "250523",
"time":       "2145",
"usage_indicator": "T",
"gs": {
    "group_control_number":   "1",
    "transaction_set_count":  "1"
},
"st": {
    "control_number": "0001",
    "segment_count":  "22"
},
"bgn": {
    "reference_number": "REF123456"
},
"ref_policy": {
    "number": "GROUP0001"
},
"sponsor": {
    "name":   "Acme TPA Corp",
    "tax_id": "12-3456789"
},
"payer": {
    "name":   "HealthPlan Inc.",
    "tax_id": "98-7654321"
},
"members": [
    {
        "yes_no_condition":      "Y",
        "relationship_code":     "18",
        "maintenance_type_code": "021",
        "benefit_status_code":   "A",
        "subscriber_number":     "SUB123456789",
        "family_number":         "001",
        "group_id":              "GROUP0001",
        "member_id_qualifier":   "XX",
        "member_id_number":      "POLICY12345",
        "dates": {
            "eligibility_begin": "20250101",
            "eligibility_end":   "20251231"
        },
        "personal": {
            "last_name":   "Doe",
            "first_name":  "Jane",
            "middle_name": "A",
            "prefix":      "Ms",
            "suffix":      "",
            "ssn":         "123-45-6789"
        },
        "contact": {
            "name":  "Jane Doe",
            "phone": "5551234567"
        },
        "address": {
            "line1":   "123 Main St",
            "line2":   "Apt 4B",
            "city":    "Metropolis",
            "state":   "NY",
            "postal":  "10001",
            "country": "US"
        },
        "demographics": {
            "dob":     "19800115",
            "gender":  "F",
            "marital": "U"
        },
        "coverage": {
            "maintenance_type":  "021",
            "insurance_line":    "HLT",
            "plan_description":  "Gold Health Plan",
            "coverage_level":    "FAM",
            "benefit_begin":     "20250101",
            "benefit_end":       "20251231",
            "policy_number":     "POLICY12345"
        }
    }
]
}
