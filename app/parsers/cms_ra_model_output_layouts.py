"""Static layouts for active CMS Part C RA model output detail records.

The CMS Part C model output file is monthly and fixed-width. We only support
PY2025+ active record types here so future record expirations can be handled
by updating the registry rather than rewriting the parser.
"""

from dataclasses import dataclass, field


@dataclass(frozen=True)
class CommonBeneficiaryFieldMapping:
    mbi: tuple[int, int]
    beneficiary_last_name: tuple[int, int]
    beneficiary_first_name: tuple[int, int]
    beneficiary_initial: tuple[int, int]
    date_of_birth: tuple[int, int]
    sex_code: tuple[int, int]


@dataclass(frozen=True)
class DetailLayout:
    record_type: str
    model_version: str
    valid_from_payment_year: int
    valid_to_payment_year: int
    default_is_pace: bool
    default_is_esrd: bool
    common_fields: CommonBeneficiaryFieldMapping
    sequential_start: int
    sequential_keys: tuple[str, ...]
    extra_fields: tuple[tuple[str, int, int], ...] = field(default_factory=tuple)
    pace_ambiguity_starts_in_payment_year: int | None = None


B_COMMON = CommonBeneficiaryFieldMapping(
    mbi=(2, 12),
    beneficiary_last_name=(14, 25),
    beneficiary_first_name=(26, 32),
    beneficiary_initial=(33, 33),
    date_of_birth=(34, 41),
    sex_code=(42, 42),
)

STANDARD_COMMON = CommonBeneficiaryFieldMapping(
    mbi=(2, 12),
    beneficiary_last_name=(13, 24),
    beneficiary_first_name=(25, 31),
    beneficiary_initial=(32, 32),
    date_of_birth=(33, 40),
    sex_code=(41, 41),
)


def _hcc_keys(*codes: int) -> tuple[str, ...]:
    return tuple(f"hcc_{code:03d}" for code in codes)


AGE_BUCKETS = (
    "0_34",
    "35_44",
    "45_54",
    "55_59",
    "60_64",
    "65_69",
    "70_74",
    "75_79",
    "80_84",
    "85_89",
    "90_94",
    "95_gt",
)

AGE_SEX_KEYS = tuple(
    f"age_group_{sex}_{bucket}"
    for sex in ("female", "male")
    for bucket in AGE_BUCKETS
)

DISABILITY_DEMOGRAPHIC_KEYS = (
    "medicaid",
    "originally_disabled_female",
    "originally_disabled_male",
)

ESRD_DEMOGRAPHIC_KEYS = (
    "originally_disabled_female",
    "originally_disabled_male",
    "originally_esrd_female",
    "originally_esrd_male",
)

JKL_CORE_HCC_KEYS = _hcc_keys(
    1, 2, 6, 8, 9, 10, 11, 12, 17, 18, 19, 21, 22, 23, 27, 28, 29, 33, 34, 35,
    39, 40, 46, 47, 48,
)

V24_HCC_KEYS = _hcc_keys(
    51, 52, 54, 55, 56, 57, 58, 59, 60, 70, 71, 72, 73, 74, 75, 76, 77, 78, 79,
    80, 82, 83, 84, 85, 86, 87, 88, 96, 99, 100, 103, 104, 106, 107, 108, 110,
    111, 112, 114, 115, 122, 124, 134, 135, 136, 137, 138, 157, 158, 159, 161,
    162, 166, 167, 169, 170, 173, 176, 186, 188, 189,
)

V22_HCC_KEYS = _hcc_keys(
    54, 55, 57, 58, 70, 71, 72, 73, 74, 75, 76, 77, 78, 79, 80, 82, 83, 84, 85,
    86, 87, 88, 96, 99, 100, 103, 104, 106, 107, 108, 110, 111, 112, 114, 115,
    122, 124, 134, 135, 136, 137, 157, 158, 161, 162, 166, 167, 169, 170, 173,
    176, 186, 188, 189,
)

M_HCC_KEYS = _hcc_keys(
    1, 2, 6, 17, 18, 19, 20, 21, 22, 23, 35, 36, 37, 38, 48, 49, 50, 51, 62, 63,
    64, 65, 68, 77, 78, 79, 80, 81, 92, 93, 94, 107, 108, 109, 111, 112, 114,
    115, 125, 126, 127, 135, 136, 137, 138, 139, 151, 152, 153, 154, 155, 180,
    181, 182, 190, 191, 192, 193, 195, 196, 197, 198, 199, 200, 201, 202, 211,
    212, 213, 221, 222, 223, 224, 225, 226, 227, 228, 229, 238, 248, 249, 253,
    254, 263, 264, 267, 276, 277, 278, 279, 280, 282, 283, 298, 300, 326, 327,
    328, 329, 379, 380, 381, 382, 383, 385, 387, 397, 398, 399, 401, 402, 405,
    409, 454, 463,
)

B_KEYS = (
    "ras_esrd_indicator_switch",
    *AGE_SEX_KEYS,
    "medicaid_female_disabled",
    "medicaid_female_aged",
    "medicaid_male_disabled",
    "medicaid_male_aged",
    "originally_disabled_female",
    "originally_disabled_male",
    *_hcc_keys(
        1, 2, 6, 8, 9, 10, 11, 12, 17, 18, 19, 21, 22, 23, 27, 28, 29, 33, 34,
        35, 39, 40, 46, 47, 48, 51, 52, 54, 55, 57, 58, 70, 71, 72, 73, 74, 75,
        76, 77, 78, 79, 80, 82, 83, 84, 85, 86, 87, 88, 96, 99, 100, 103, 104,
        106, 107, 108, 110, 111, 112, 114, 115, 122, 124, 134, 135, 136, 137,
        138, 139, 140, 141, 157, 158, 159, 160, 161, 162, 166, 167, 169, 170,
        173, 176, 186, 188, 189,
    ),
    "disabled_hcc_006",
    "disabled_hcc_034",
    "disabled_hcc_046",
    "disabled_hcc_054",
    "disabled_hcc_055",
    "disabled_hcc_110",
    "disabled_hcc_176",
    "cancer_immune",
    "chf_copd",
    "chf_renal",
    "copd_card_resp_fail",
    "diabetes_chf",
    "sepsis_card_resp_fail",
    "medicaid",
    "originally_disabled",
    "disabled_hcc_039",
    "disabled_hcc_077",
    "disabled_hcc_085",
    "disabled_hcc_161",
    "art_openings_pressure_ulcer",
    "asp_spec_bact_pneum_pres_ulc",
    "copd_asp_spec_bact_pneum",
    "disabled_pressure_ulcer",
    "schizophrenia_chf",
    "schizophrenia_copd",
    "schizophrenia_seizures",
    "sepsis_artif_openings",
    "sepsis_asp_spec_bact_pneum",
    "sepsis_pressure_ulcer",
)

J_KEYS = (
    *AGE_SEX_KEYS,
    *DISABILITY_DEMOGRAPHIC_KEYS,
    *JKL_CORE_HCC_KEYS,
    *V24_HCC_KEYS,
    "hcc_47_gcancer",
    "diabetes_chf",
    "chf_gcopdcf",
    "hcc_85_grenal_v_24",
    "gcopdcf_card_resp_fail",
    "hcc_85_hcc_96",
    "gsubstanceusedisorder_gpsych",
    "sepsis_pressure_ulcer",
    "sepsis_artif_openings",
    "art_openings_pressure_ulcer",
    "gcopdcf_asp_spec_bact_pneum",
    "asp_spec_bact_pneum_pres_ulc",
    "sepsis_asp_spec_bact_pneum",
    "schizophrenia_gcopdcf",
    "schizophrenia_chf",
    "schizophrenia_seizures",
    "disabled_hcc_85",
    "disabled_pressure_ulcer",
    "disabled_hcc_161",
    "disabled_hcc_39",
    "disabled_hcc_77",
    "disabled_hcc_6",
)

K_KEYS = (
    *AGE_SEX_KEYS,
    *DISABILITY_DEMOGRAPHIC_KEYS,
    *JKL_CORE_HCC_KEYS,
    *V22_HCC_KEYS,
    "hcc_47_gcancer",
    "hcc_85_gdiabetesmellit",
    "hcc_85_gcopdcf",
    "hcc_85_grenal",
    "grespdepandarre_gcopdcf",
    "hcc_85_hcc_96",
    "gsubstanceabuse_gpsychiatric",
    "sepsis_pressure_ulcer",
    "sepsis_artif_openings",
    "art_openings_pressure_ulcer",
    "gcopdcf_asp_spec_bact_pneum",
    "asp_spec_bact_pneum_pres_ulc",
    "sepsis_asp_spec_bact_pneum",
    "schizophrenia_gcopdcf",
    "schizophrenia_chf",
    "schizophrenia_seizures",
    "disabled_hcc_85",
    "disabled_pressure_ulcer",
    "disabled_hcc_161",
    "disabled_hcc_39",
    "disabled_hcc_77",
    "disabled_hcc_6",
)

L_KEYS = (
    *AGE_SEX_KEYS,
    *ESRD_DEMOGRAPHIC_KEYS,
    *JKL_CORE_HCC_KEYS,
    *V24_HCC_KEYS,
    "hcc_47_gcancer",
    "diabetes_chf",
    "chf_gcopdcf",
    "hcc_85_grenal_v_24",
    "gcopdcf_card_resp_fail",
    "hcc_85_hcc_96",
    "nonaged_gsubstance_useds_gpsych",
    "gsubstanceusedisorder_gpsych_v_24",
    "sepsis_pressure_ulcer_v_24",
    "sepsis_artif_openings",
    "art_openings_press_ulcer_v_24",
    "gcopdcf_asp_spec_b_pneum",
    "asp_spec_b_pneum_pres_ulc_v_24",
    "sepsis_asp_spec_bact_pneum",
    "schizophrenia_gcopdcf",
    "schizophrenia_chf",
    "schizophrenia_seizures",
    "nonaged_hcc_6",
    "nonaged_hcc_34",
    "nonaged_hcc_46",
    "nonaged_hcc_110",
    "nonaged_hcc_176",
    "nonaged_hcc_85",
    "nonaged_pressure_ulcer_v_24",
    "nonaged_hcc_161",
    "nonaged_hcc_39",
    "nonaged_hcc_77",
)

M_KEYS = (
    *AGE_SEX_KEYS,
    *DISABILITY_DEMOGRAPHIC_KEYS,
    *M_HCC_KEYS,
    "diabetes_hf",
    "hf_chr_lung",
    "hf_kidney",
    "chr_lung_card_resp_fail",
    "hf_hcc_238",
    "gsubusedisorder_gpsych",
    "disabled_hf",
    "disabled_ulcer",
    "disabled_cancer",
    "disabled_neuro",
    "disabled_chr_lung",
)


DETAIL_LAYOUTS = {
    "B": DetailLayout(
        record_type="B",
        model_version="V21",
        valid_from_payment_year=2012,
        valid_to_payment_year=2026,
        default_is_pace=True,
        default_is_esrd=True,
        common_fields=B_COMMON,
        sequential_start=52,
        sequential_keys=B_KEYS,
    ),
    "J": DetailLayout(
        record_type="J",
        model_version="V24",
        valid_from_payment_year=2020,
        valid_to_payment_year=2025,
        default_is_pace=False,
        default_is_esrd=False,
        common_fields=STANDARD_COMMON,
        sequential_start=42,
        sequential_keys=J_KEYS,
        extra_fields=(("payment_hcc_count", 177, 178),),
    ),
    "K": DetailLayout(
        record_type="K",
        model_version="V22",
        valid_from_payment_year=2020,
        valid_to_payment_year=2026,
        default_is_pace=True,
        default_is_esrd=False,
        common_fields=STANDARD_COMMON,
        sequential_start=42,
        sequential_keys=K_KEYS,
    ),
    "L": DetailLayout(
        record_type="L",
        model_version="V24",
        valid_from_payment_year=2023,
        valid_to_payment_year=2026,
        default_is_pace=False,
        default_is_esrd=True,
        common_fields=STANDARD_COMMON,
        sequential_start=42,
        sequential_keys=L_KEYS,
        pace_ambiguity_starts_in_payment_year=2026,
    ),
    "M": DetailLayout(
        record_type="M",
        model_version="V28",
        valid_from_payment_year=2024,
        valid_to_payment_year=2026,
        default_is_pace=False,
        default_is_esrd=False,
        common_fields=STANDARD_COMMON,
        sequential_start=42,
        sequential_keys=M_KEYS,
        extra_fields=(("payment_hcc_count", 195, 196),),
        pace_ambiguity_starts_in_payment_year=2026,
    ),
}
