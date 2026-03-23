ALLOWED_EXTENSIONS = {
    'image/png': 'png',
    'image/jpeg': 'jpg',
    'application/pdf': 'pdf',
    'image/svg+xml': 'svg'
}

ALLOWED_SIZE = 5 * 1024 * 1024

DOCUMENTS_TYPES = {
    1: "relieving_letters",
    2: "salary_slips",
    3: "10th_marksheet",
    4: "10th_passing_certificate",
    5: "12th_marksheet",
    6: "12th_passing_certificate",
    7: "grad_marksheet",
    8: "grad_passing_certificate",
    9: "post_grad_marksheet",
    10: "post_grad_passing_certificate",
    11: "additional_marksheet",
    12: "additional_certificate",
    13: "pan_card",
    14: "passport",
    15: "dob_proof",
    16: "address_proof_present",
    17: "address_proof_permanent",
    18: "light_bill_tele_bill_maintenance_bill",
    19: "bank_account_information",
    20: "profile_picture",
    21: "offer_letters",
    22: "experience_letters",
    23: "increment_letters",
}

CATEGORY_TYPES = ["personal","professional","educational","companies"]

BLUERAY_COMPANY_NAME = "Blueray Automation Private Limited"
HEXAFOLD_COMPANY_NAME = "Hexafold Tech Private Limited"
COMPANY_ADDRESS = "408 Sej plaza, Marve road, Malad west, Mumbai, Maharashtra - 400064"

ORDER_TYPES = ["asc", "desc"]


ASSET_ACTIVITY_STATUSES = {
    "in_stock": "Asset added to Inventory",
    "assigned": "Assigned to",
    "under_maintenance": "Under repair",
    "unassigned": "Asset Unassign",
    "expire": "Asset Discontinue"
}


ALLOWED_ASSET_UPDATE_FIELDS_HISTORY = ['company_id', 'asset_image_id']
    
    