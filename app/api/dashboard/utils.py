def modifying_all_data(holiday_list, today_birthday_list, week_birthday_list, month_birthday_list,
                              today_work_anniversary_list, week_work_anniversary_list, month_work_anniversary_list,
                              new_joiners_list, today_leaves_list, week_leaves_list, month_leaves_list,
                              Employee_list, Employee_leaves_list, Employee_present_list, all_attendance, team_attendance, employee_leave_balance,
                    current_employee_attendance, past_week_attendance, total_present_days):
    
    holiday_dicts = [{'date': holiday.date, 'name': holiday.name} for holiday in holiday_list]    

    today_birthday_dicts = [
        {'name': birthday.first_name + ' ' + birthday.last_name, 'date': birthday.dob.date()} 
        for birthday in today_birthday_list]
    
    week_birthday_dicts = [
        {'name': birthday.first_name + ' ' + birthday.last_name, 'date': birthday.dob.date()} 
        for birthday in week_birthday_list]
    
    month_birthday_dicts = [
        {'date': birthday.dob.date(), 'name': birthday.first_name + ' ' + birthday.last_name} 
        for birthday in month_birthday_list] 

    today_anniversary_dicts =  [
        {'name': anniversary.first_name + ' ' + anniversary.last_name, 'date': anniversary.doj.date()} 
        for anniversary in today_work_anniversary_list]
    
    week_anniversary_dicts =  [
        {'name': anniversary.first_name + ' ' + anniversary.last_name, 'date': anniversary.doj.date()} 
        for anniversary in week_work_anniversary_list]
    
    month_anniversary_dicts =  [
        {'name': anniversary.first_name + ' ' + anniversary.last_name, 'date': anniversary.doj.date()} 
        for anniversary in month_work_anniversary_list]
    
    new_joiners_dicts =  [
        {'name': f"{joiners.first_name} {joiners.last_name}", 'date': joiners.doj.date()} 
        for joiners in new_joiners_list]
    
    today_leaves_dicts = [
        {'name': leaves.first_name + ' ' + leaves.last_name,
        'start_date': leaves.start_date.date(),'end_date': leaves.end_date.date()}
        for leaves in today_leaves_list]
    
    week_leaves_dicts = [
        {'name': leaves.fisrt_name + ' ' + leaves.last_name,
        'start_date': leaves.start_date.date(),'end_date': leaves.end_date.date()}
        for leaves in week_leaves_list]
    
    month_leaves_dicts =  [
        {'name': leaves.fisrt_name + ' ' + leaves.last_name,
        'start_date': leaves.start_date.date(),'end_date': leaves.end_date.date()}
        for leaves in month_leaves_list]    

    final_absent_employees = abs(len(Employee_leaves_list) + len(Employee_present_list) - len(Employee_list))
    
    response = {}
    # response['holiday'] = holiday_dicts
    response["event"] = {
        'today_birthday': today_birthday_dicts,
        'weekly_birthdays': week_birthday_dicts,
        'monthly_birthday': month_birthday_dicts,
        "today_work_anniversaries": today_anniversary_dicts,
        "weekly_work_anniversaries": week_anniversary_dicts,
        "monthly_work_anniversaries": month_anniversary_dicts,
        "new_joiners": new_joiners_dicts
    }
    response['upcoming_leaves'] = {
        "today": today_leaves_dicts,
        "week": week_leaves_dicts,
        "month": month_leaves_dicts
    }
    response['attendance'] = {
        "all_attendance": all_attendance,
        "team_attendance": team_attendance
    }
    
    average_hours = 0
    total_hours = 0
    count = 0
    if len(past_week_attendance) > 0:
        for key in past_week_attendance:
            check_in = key.check_in
            check_out = key.check_out
            if check_in and check_out:
                total_hours += (check_out - check_in).total_seconds()
                count += 1

        if count > 0:
            average_hours = total_hours / (count * 9 * 60 * 60)
            
    response['emp_attendance'] = {
        'login_time': current_employee_attendance.check_in if current_employee_attendance else "",
        'logout_time': current_employee_attendance.check_out if current_employee_attendance else "",
        'worked_hours': _get_time_diff(current_employee_attendance.check_out, current_employee_attendance.check_in) \
            if (current_employee_attendance and current_employee_attendance.check_out) else "",
        'average_hours': average_hours * 9 if average_hours != 0 else 0
    }
    response['leave_balance'] = employee_leave_balance
    response['Total_Employees'] = len(Employee_list)
    response['Todays_present'] = len(Employee_present_list)
    response['Todays_absent'] = final_absent_employees
    response['total_present_days'] = total_present_days

    return response

def _get_time_diff(logout_time, login_time):
    time_difference = logout_time - login_time
    total_seconds = int(time_difference.total_seconds())
    hours = total_seconds // 3600
    minutes = (total_seconds % 3600) // 60
    seconds = total_seconds % 60
    return f"{hours}:{minutes}:{seconds}"