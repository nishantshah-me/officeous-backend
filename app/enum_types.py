from enum import Enum

class CategoryChoices(str, Enum):
    personal = "personal"
    professional = "professional"
    educational = "educational"
    companies = "companies"


class TodoTaskTypeEnum(Enum):
    BUG = 'Bug'
    FEATURE = 'Feature' 
    ENHANCEMENT = 'Enhancement', 
    REWORK = 'Rework'
    
    
class TodoPriorityEnum(Enum):
    HIGHEST = 'Highest'
    HIGH = 'High'
    MEDIUM = 'Medium'
    LOW = 'Low'

class AssetStatusEnum(str, Enum):
    AVAILABLE = "available"
    ASSIGNED = "assigned"
    NOT_AVAILABLE = "not_available"
    DISCONTINUE = 'discontinue'
    UNDER_MAINTAINENCE = 'under_mantainence'

class AssetActivityEnum(Enum):
    in_stock = 'in_stock'
    unassigned = 'unassigned'
    assigned = 'assigned'
    under_maintenance = 'under_maintenance'
    expire = 'expire'
    asset_info_edited = 'asset_info_edited'

class StatusEnum(Enum):
    active = "Active"
    in_active = "InActive"
    blocked = "Blocked"


class EmployeeCheckInType(Enum):
    OFFICE_CHECK_IN = "OFFICE CHECK IN"
    REMOTE_CHECK_IN = "REMOTE CHECK IN"
    WFH_CHECK_IN = "WFH"
    SL = "Sick Leave"


class EmployeeWorkModeEnum(Enum):
    WFH = "WFH"
    REMOTE = "REMOTE"
    WFO = "WFO"
    HYBRID = "HYBRID"
    CHECK_IN_NOT_REQUIRED = "CHECK IN NOT REQUIRED"
