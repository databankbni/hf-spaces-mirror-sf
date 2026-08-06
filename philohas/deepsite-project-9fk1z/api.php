<?php
require_once 'config.php';

$method = $_SERVER['REQUEST_METHOD'];
$input = json_decode(file_get_contents('php://input'), true);

// Sanitize input
$input = $input ? sanitize($pdo, $input) : [];

switch($method) {
    case 'GET':
        handleGet($pdo);
        break;
        
    case 'POST':
        handlePost($pdo, $input);
        break;
        
    default:
        jsonResponse(['error' => 'Method not allowed'], 405);
}

function handleGet($pdo) {
    try {
        $action = $_GET['action'] ?? null;
        
        // Handle specific GET actions
        if ($action === 'get_expenses' && isset($_GET['bookingId'])) {
            $stmt = $pdo->prepare("SELECT * FROM booking_expenses WHERE booking_id = ? ORDER BY created_at DESC");
            $stmt->execute([$_GET['bookingId']]);
            jsonResponse($stmt->fetchAll());
            return;
        }
        
        if ($action === 'get_company_expenses') {
            $stmt = $pdo->query("SELECT * FROM company_expenses ORDER BY created_at DESC");
            $rows = $stmt->fetchAll();
            $result = [];
            foreach ($rows as $row) {
                $item = [];
                foreach ($row as $key => $value) {
                    $camelKey = str_replace('_', '', lcfirst(ucwords($key, '_')));
                    $item[$camelKey] = $value;
                }
                $result[] = $item;
            }
            jsonResponse($result);
            return;
        }
        
        $data = [
            'bookings' => fetchTable($pdo, 'bookings'),
            'tours' => fetchTable($pdo, 'tours'),
            'customers' => fetchTable($pdo, 'customers'),
            'staff' => fetchTable($pdo, 'staff'),
            'payments' => fetchTable($pdo, 'payments'),
            'quotes' => fetchTable($pdo, 'quotes'),
            'invoices' => fetchTable($pdo, 'invoices'),
            'posters' => fetchTable($pdo, 'posters'),
            'passwordVault' => fetchTable($pdo, 'password_vault'),
            'companyExpenses' => fetchTable($pdo, 'company_expenses'),
            'tasks' => fetchTable($pdo, 'tasks'),
            'settings' => fetchSettings($pdo),
            'lastBackup' => null
        ];
        
        jsonResponse($data);
        
    } catch(PDOException $e) {
        jsonResponse(['error' => 'Database error: ' . $e->getMessage()], 500);
    }
}

function handlePost($pdo, $input) {
    if (!isset($input['action'])) {
        jsonResponse(['error' => 'No action specified'], 400);
    }
    
    $action = $input['action'];
    $data = $input['data'] ?? [];
    
    try {
        switch($action) {
            case 'add_booking':
                insertRecord($pdo, 'bookings', $data);
                break;
            case 'update_booking':
                // Calculate profit if costs changed
                if (isset($data['packageCost']) || isset($data['totalPrice'])) {
                    $expenses = getBookingExpensesTotal($pdo, $data['id']);
                    $packageCost = $data['packageCost'] ?? getPackageCost($pdo, $data['id']);
                    $totalPrice = $data['totalPrice'] ?? getTotalPrice($pdo, $data['id']);
                    $data['profit'] = $totalPrice - $packageCost - $expenses;
                }
                updateRecord($pdo, 'bookings', $data, $data['id']);
                break;
                
            case 'add_expense':
                insertRecord($pdo, 'booking_expenses', $data);
                // Update booking profit
                updateBookingProfit($pdo, $data['bookingId']);
                break;
                
            case 'update_expense':
                updateRecord($pdo, 'booking_expenses', $data, $data['id']);
                updateBookingProfit($pdo, $data['bookingId']);
                break;
                
            case 'delete_expense':
                $bookingId = getBookingIdFromExpense($pdo, $data['id']);
                deleteRecord($pdo, 'booking_expenses', $data['id']);
                if ($bookingId) updateBookingProfit($pdo, $bookingId);
                break;
                
            case 'approve_expense':
                $data['status'] = 'approved';
                $data['approvedBy'] = $data['managerId'];
                $data['approvedAt'] = date('Y-m-d H:i:s');
                updateRecord($pdo, 'booking_expenses', $data, $data['id']);
                updateBookingProfit($pdo, $data['bookingId']);
                break;
            case 'delete_booking':
                deleteRecord($pdo, 'bookings', $data['id']);
                break;
                
            case 'add_tour':
                insertRecord($pdo, 'tours', $data);
                break;
            case 'update_tour':
                updateRecord($pdo, 'tours', $data, $data['id']);
                break;
            case 'delete_tour':
                deleteRecord($pdo, 'tours', $data['id']);
                break;
                
            case 'add_customer':
                insertRecord($pdo, 'customers', $data);
                break;
            case 'update_customer':
                updateRecord($pdo, 'customers', $data, $data['id']);
                break;
            case 'delete_customer':
                deleteRecord($pdo, 'customers', $data['id']);
                break;
                
            case 'add_staff':
                insertRecord($pdo, 'staff', $data);
                break;
            case 'update_staff':
                updateRecord($pdo, 'staff', $data, $data['id']);
                break;
            case 'delete_staff':
                // Only managers can delete staff
                $requesterEmail = $data['requesterEmail'] ?? '';
                if (!$requesterEmail) {
                    jsonResponse(['error' => 'Manager authentication required'], 403);
                }
                $checkStmt = $pdo->prepare("SELECT role FROM staff WHERE email = ?");
                $checkStmt->execute([$requesterEmail]);
                $requester = $checkStmt->fetch();
                if (!$requester || ($requester['role'] !== 'manager' && $requester['role'] !== 'admin')) {
                    jsonResponse(['error' => 'Only managers can delete staff'], 403);
                }
                deleteRecord($pdo, 'staff', $data['id']);
                break;
                
            case 'add_payment':
                insertRecord($pdo, 'payments', $data);
                break;
            case 'update_payment':
                updateRecord($pdo, 'payments', $data, $data['id']);
                break;
            case 'delete_payment':
                deleteRecord($pdo, 'payments', $data['id']);
                break;
                
            case 'add_quote':
                insertRecord($pdo, 'quotes', $data);
                break;
            case 'update_quote':
                updateRecord($pdo, 'quotes', $data, $data['id']);
                break;
                
            case 'add_invoice':
                insertRecord($pdo, 'invoices', $data);
                break;
            case 'update_invoice':
                updateRecord($pdo, 'invoices', $data, $data['id']);
                break;
                
            case 'add_poster':
                insertRecord($pdo, 'posters', $data);
                break;
            case 'update_poster':
                updateRecord($pdo, 'posters', $data, $data['id']);
                break;
            case 'delete_poster':
                deleteRecord($pdo, 'posters', $data['id']);
                break;
                
            case 'add_password':
                insertRecord($pdo, 'password_vault', $data);
                break;
            case 'update_password':
                updateRecord($pdo, 'password_vault', $data, $data['id']);
                break;
            case 'delete_password':
                deleteRecord($pdo, 'password_vault', $data['id']);
                break;
                
            case 'add_task':
                insertRecord($pdo, 'tasks', $data);
                break;
            case 'update_task':
                updateRecord($pdo, 'tasks', $data, $data['id']);
                break;
            case 'delete_task':
                deleteRecord($pdo, 'tasks', $data['id']);
                break;
                
            case 'update_settings':
                updateSettings($pdo, $data);
                break;

            // ========== HRM ACTIONS ==========
            case 'add_attendance':
                handleAttendance($pdo, $data);
                break;
            case 'get_attendance':
                getAttendance($pdo);
                break;
            case 'add_leave_request':
                insertRecord($pdo, 'leave_requests', $data);
                break;
            case 'update_leave_request':
                updateLeaveRequest($pdo, $data);
                break;
            case 'get_leave_requests':
                jsonResponse(fetchTable($pdo, 'leave_requests'));
                break;
            case 'generate_payroll':
                generatePayroll($pdo, $data);
                break;
            case 'get_payroll':
                getPayroll($pdo);
                break;
                
            case 'add_company_expense':
                insertRecord($pdo, 'company_expenses', $data);
                break;
                
            case 'approve_company_expense':
                $data['status'] = 'approved';
                updateRecord($pdo, 'company_expenses', $data, $data['id']);
                break;
                
            case 'chat_ai':
                handleChatAI($pdo, $data);
                break;
                
            case 'login':
                handleLogin($pdo, $data);
                break;
                
            case 'send_otp_email':
                // Send OTP via PHP mail() – no external API keys needed
                $otp = $data['otp'] ?? '';
                $recipient = $data['recipient'] ?? 'info@tourluxiasafaris.co.ke';
                $subject = "Tourluxia OTP";
                $message = "Your OTP code is: $otp\n\nIt expires in 10 minutes.";
                $headers = "From: noreply@tourluxiasafaris.co.ke\r\n";
                if (mail($recipient, $subject, $message, $headers)) {
                    jsonResponse(['success' => true, 'msg' => 'OTP sent']);
                } else {
                    jsonResponse(['error' => 'Mail could not be sent'], 500);
                }
                break;

            default:
                jsonResponse(['error' => 'Unknown action'], 400);
        }
    } catch(PDOException $e) {
        jsonResponse(['error' => 'Database error: ' . $e->getMessage()], 500);
    }
}

function fetchTable($pdo, $table) {
    $stmt = $pdo->query("SELECT * FROM $table ORDER BY created_at DESC");
    $rows = $stmt->fetchAll();
    
    // Convert to camelCase keys for JS compatibility
    $result = [];
    foreach ($rows as $row) {
        $item = [];
        foreach ($row as $key => $value) {
            $camelKey = str_replace('_', '', lcfirst(ucwords($key, '_')));
            $item[$camelKey] = $value;
        }
        $result[] = $item;
    }
    return $result;
}

function fetchSettings($pdo) {
    $stmt = $pdo->query("SELECT * FROM settings WHERE id = 1");
    $row = $stmt->fetch();
    
    if (!$row) {
        return [
            'companyName' => 'Tourluxia Safaris',
            'currency' => 'USD',
            'taxRate' => 0,
            'email' => 'info@tourluxiasafaris.co.ke',
            'phone' => '+25769690874',
            'address' => 'Muthaiga business center, Nairobi',
            'taxId' => ''
        ];
    }
    
    return [
        'companyName' => $row['company_name'],
        'currency' => $row['currency'],
        'taxRate' => (float)$row['tax_rate'],
        'email' => $row['email'],
        'phone' => $row['phone'],
        'address' => $row['address'],
        'taxId' => $row['tax_id'],
        'emailjsPublicKey' => $row['emailjs_public_key'] ?? '',
        'emailjsServiceId' => $row['emailjs_service_id'] ?? '',
        'emailjsTemplateId' => $row['emailjs_template_id'] ?? '',
        'otpRecipientEmail' => $row['otp_recipient_email'] ?? '',
        'aiApiKey' => $row['ai_api_key'] ?? '',
        'aiModel' => $row['ai_model'] ?? 'gpt-3.5-turbo'
    ];
}

// Cache of table column names – prevents "Unknown column" errors when JS sends
// fields that don't exist in the DB yet (e.g. type, adults, kids, created_by on invoices)
$columnCache = [];

function getTableColumns($pdo, $table) {
    global $columnCache;
    if (!isset($columnCache[$table])) {
        $stmt = $pdo->query("SHOW COLUMNS FROM $table");
        $columnCache[$table] = [];
        while ($col = $stmt->fetch(PDO::FETCH_ASSOC)) {
            $columnCache[$table][] = $col['Field'];
        }
    }
    return $columnCache[$table];
}

function insertRecord($pdo, $table, $data) {
    if (empty($data)) {
        jsonResponse(['error' => 'No data provided'], 400);
    }
    
    // Convert camelCase to snake_case for DB
    $dbData = [];
    foreach ($data as $key => $value) {
        $snakeKey = strtolower(preg_replace('/([A-Z])/', '_$1', $key));
        $dbData[$snakeKey] = $value;
    }
    
    // Only include columns that actually exist in the table
    // This prevents INSERT failures from new JS fields that don't have DB columns yet
    $validCols = getTableColumns($pdo, $table);
    $filteredData = [];
    foreach ($dbData as $key => $value) {
        if (in_array($key, $validCols)) {
            $filteredData[$key] = $value;
        }
    }
    
    if (empty($filteredData)) {
        jsonResponse(['error' => 'No valid columns to insert'], 400);
    }
    
    $columns = array_keys($filteredData);
    $values = array_values($filteredData);
    $placeholders = array_fill(0, count($values), '?');
    
    $sql = "INSERT INTO $table (" . implode(',', $columns) . ") VALUES (" . implode(',', $placeholders) . ")";
    $stmt = $pdo->prepare($sql);
    $stmt->execute($values);
    
    jsonResponse(['success' => true, 'id' => $filteredData['id'] ?? $pdo->lastInsertId()]);
}

function updateRecord($pdo, $table, $data, $id) {
    if (empty($data) || !$id) {
        jsonResponse(['error' => 'No data or ID provided'], 400);
    }
    
    // Convert camelCase to snake_case
    $dbData = [];
    foreach ($data as $key => $value) {
        $snakeKey = strtolower(preg_replace('/([A-Z])/', '_$1', $key));
        $dbData[$snakeKey] = $value;
    }
    
    // Only include columns that actually exist in the table
    $validCols = getTableColumns($pdo, $table);
    
    $sets = [];
    $values = [];
    
    foreach ($dbData as $key => $value) {
        if ($key !== 'id' && in_array($key, $validCols)) {
            $sets[] = "$key = ?";
            $values[] = $value;
        }
    }
    
    if (empty($sets)) {
        // Nothing to update — still return success so callers don't crash
        jsonResponse(['success' => true]);
        return;
    }
    
    $values[] = $id;
    
    $sql = "UPDATE $table SET " . implode(',', $sets) . " WHERE id = ?";
    $stmt = $pdo->prepare($sql);
    $stmt->execute($values);
    
    jsonResponse(['success' => true]);
}

function deleteRecord($pdo, $table, $id) {
    if (!$id) {
        jsonResponse(['error' => 'No ID provided'], 400);
    }
    
    $stmt = $pdo->prepare("DELETE FROM $table WHERE id = ?");
    $stmt->execute([$id]);
    
    jsonResponse(['success' => true]);
}

function getBookingExpensesTotal($pdo, $bookingId) {
    $stmt = $pdo->prepare("SELECT SUM(amount) as total FROM booking_expenses WHERE booking_id = ? AND status = 'approved'");
    $stmt->execute([$bookingId]);
    $result = $stmt->fetch();
    return floatval($result['total'] ?? 0);
}

function getPackageCost($pdo, $bookingId) {
    $stmt = $pdo->prepare("SELECT package_cost FROM bookings WHERE id = ?");
    $stmt->execute([$bookingId]);
    $result = $stmt->fetch();
    return floatval($result['package_cost'] ?? 0);
}

function getTotalPrice($pdo, $bookingId) {
    $stmt = $pdo->prepare("SELECT total_price FROM bookings WHERE id = ?");
    $stmt->execute([$bookingId]);
    $result = $stmt->fetch();
    return floatval($result['total_price'] ?? 0);
}

function updateBookingProfit($pdo, $bookingId) {
    $expenses = getBookingExpensesTotal($pdo, $bookingId);
    $packageCost = getPackageCost($pdo, $bookingId);
    $totalPrice = getTotalPrice($pdo, $bookingId);
    $profit = $totalPrice - $packageCost - $expenses;
    
    $stmt = $pdo->prepare("UPDATE bookings SET profit = ? WHERE id = ?");
    $stmt->execute([$profit, $bookingId]);
}

function getBookingIdFromExpense($pdo, $expenseId) {
    $stmt = $pdo->prepare("SELECT booking_id FROM booking_expenses WHERE id = ?");
    $stmt->execute([$expenseId]);
    $result = $stmt->fetch();
    return $result['booking_id'] ?? null;
}

function updateSettings($pdo, $data) {
    // Base fields that always exist
    $fields = [
        'company_name' => $data['companyName'] ?? '',
        'currency' => $data['currency'] ?? 'USD',
        'tax_rate' => $data['taxRate'] ?? 0,
        'email' => $data['email'] ?? '',
        'phone' => $data['phone'] ?? '',
        'address' => $data['address'] ?? '',
        'tax_id' => $data['taxId'] ?? ''
    ];
    
    // Optional fields (may not exist on older DB versions)
    $optional = [
        'emailjs_public_key' => $data['emailjsPublicKey'] ?? '',
        'emailjs_service_id' => $data['emailjsServiceId'] ?? '',
        'emailjs_template_id' => $data['emailjsTemplateId'] ?? '',
        'otp_recipient_email' => $data['otpRecipientEmail'] ?? $data['email'] ?? 'info@tourluxiasafaris.co.ke'
    ];
    
    // Check which optional columns actually exist
    $existingCols = [];
    $colStmt = $pdo->query("SHOW COLUMNS FROM settings");
    while ($col = $colStmt->fetch(PDO::FETCH_ASSOC)) {
        $existingCols[] = $col['Field'];
    }
    
    foreach ($optional as $col => $val) {
        if (in_array($col, $existingCols)) {
            $fields[$col] = $val;
        }
    }
    
    $sets = [];
    $values = [];
    foreach ($fields as $col => $val) {
        $sets[] = "`$col` = ?";
        $values[] = $val;
    }
    $values[] = 1; // id
    
    $sql = "UPDATE settings SET " . implode(', ', $sets) . " WHERE id = ?";
    $stmt = $pdo->prepare($sql);
    $stmt->execute($values);
    
    jsonResponse(['success' => true]);
}

// ========== HRM FUNCTIONS ==========
function handleAttendance($pdo, $data) {
    $staffId = $data['staffId'] ?? '';
    $type = $data['type'] ?? 'check_in'; // check_in or check_out
    $manualTime = $data['manualTime'] ?? null;
    
    if (empty($staffId)) {
        jsonResponse(['error' => 'Staff ID required'], 400);
    }
    
    // Use manual time if provided, else current time
    $timestamp = $manualTime ? date('Y-m-d H:i:s', strtotime($manualTime)) : date('Y-m-d H:i:s');
    $today = date('Y-m-d');
    
    if ($type === 'check_in') {
        // Check if already checked in today
        $stmt = $pdo->prepare("SELECT id FROM attendance WHERE staff_id = ? AND date = ? AND check_in IS NOT NULL");
        $stmt->execute([$staffId, $today]);
        if ($stmt->fetch()) {
            jsonResponse(['error' => 'Already checked in today'], 400);
        }
        // Insert new attendance record
        insertRecord($pdo, 'attendance', [
            'staffId' => $staffId,
            'date' => $today,
            'checkIn' => $timestamp,
            'status' => 'present'
        ]);
    } elseif ($type === 'check_out') {
        // Find today's record without check_out
        $stmt = $pdo->prepare("SELECT id FROM attendance WHERE staff_id = ? AND date = ? AND check_in IS NOT NULL AND check_out IS NULL");
        $stmt->execute([$staffId, $today]);
        $row = $stmt->fetch();
        if ($row) {
            updateRecord($pdo, 'attendance', [
                'id' => $row['id'],
                'checkOut' => $timestamp
            ], $row['id']);
        } else {
            jsonResponse(['error' => 'No active check-in found for today'], 400);
        }
    }
    jsonResponse(['success' => true]);
}

function getAttendance($pdo) {
    $date = $_GET['date'] ?? date('Y-m-d');
    $staffId = $_GET['staffId'] ?? null;
    
    if ($staffId) {
        $stmt = $pdo->prepare("SELECT * FROM attendance WHERE staff_id = ? AND date = ?");
        $stmt->execute([$staffId, $date]);
    } else {
        $stmt = $pdo->prepare("SELECT * FROM attendance WHERE date = ?");
        $stmt->execute([$date]);
    }
    $rows = $stmt->fetchAll();
    // Convert keys to camelCase
    $result = [];
    foreach ($rows as $row) {
        $item = [];
        foreach ($row as $key => $value) {
            $camelKey = str_replace('_', '', lcfirst(ucwords($key, '_')));
            $item[$camelKey] = $value;
        }
        $result[] = $item;
    }
    jsonResponse($result);
}

function updateLeaveRequest($pdo, $data) {
    $id = $data['id'] ?? null;
    $status = $data['status'] ?? 'pending';
    if (!$id) jsonResponse(['error' => 'Leave request ID required'], 400);
    
    updateRecord($pdo, 'leave_requests', [
        'id' => $id,
        'status' => $status,
        'approvedBy' => $_SESSION['manager_email'] ?? 'system',
        'approvedAt' => date('Y-m-d H:i:s')
    ], $id);
    jsonResponse(['success' => true]);
}

function generatePayroll($pdo, $data) {
    $month = $data['month'] ?? date('Y-m');
    if (!preg_match('/^\d{4}-\d{2}$/', $month)) {
        jsonResponse(['error' => 'Invalid month format (YYYY-MM)'], 400);
    }
    
    // Get all staff
    $staffStmt = $pdo->query("SELECT * FROM staff");
    $staff = $staffStmt->fetchAll();
    
    $pdo->beginTransaction();
    try {
        foreach ($staff as $s) {
            // Calculate salary based on attendance (using default salary from staff table or custom)
            $salary = floatval($s['salary'] ?? 0);
            if ($salary <= 0) continue;
            
            // Count working days in month (excluding weekends? Or approximate)
            $year = intval(substr($month, 0, 4));
            $monthNum = intval(substr($month, 5, 2));
            $totalDays = cal_days_in_month(CAL_GREGORIAN, $monthNum, $year);
            
            // Get attendance for month
            $attStmt = $pdo->prepare("SELECT COUNT(*) as present_days FROM attendance WHERE staff_id = ? AND date BETWEEN ? AND ? AND status = 'present'");
            $attStmt->execute([$s['id'], "$month-01", "$month-$totalDays"]);
            $presentDays = intval($attStmt->fetch()['present_days']);
            
            // Simple: deduction for absent days (assuming 26 working days in a month)
            $workingDays = 26; // approximate
            $perDaySalary = $salary / $workingDays;
            $absentDays = max(0, $workingDays - $presentDays);
            $deductions = $perDaySalary * $absentDays;
            $netPay = $salary - $deductions;
            
            // Check if payroll already exists for this month
            $checkStmt = $pdo->prepare("SELECT id FROM payroll_records WHERE staff_id = ? AND month = ?");
            $checkStmt->execute([$s['id'], $month]);
            if ($checkStmt->fetch()) {
                // Update existing
                $updateStmt = $pdo->prepare("UPDATE payroll_records SET gross_salary=?, deductions=?, net_pay=? WHERE staff_id=? AND month=?");
                $updateStmt->execute([$salary, $deductions, $netPay, $s['id'], $month]);
            } else {
                // Insert new
                $insertStmt = $pdo->prepare("INSERT INTO payroll_records (id, staff_id, month, gross_salary, deductions, net_pay, created_at) VALUES (?,?,?,?,?,?,?)");
                $insertStmt->execute([
                    'PAY-' . uniqid(),
                    $s['id'],
                    $month,
                    $salary,
                    $deductions,
                    $netPay,
                    date('Y-m-d H:i:s')
                ]);
            }
        }
        $pdo->commit();
        jsonResponse(['success' => true, 'msg' => 'Payroll generated']);
    } catch (Exception $e) {
        $pdo->rollBack();
        jsonResponse(['error' => 'Payroll generation failed: ' . $e->getMessage()], 500);
    }
}

function getPayroll($pdo) {
    $month = $_GET['month'] ?? null;
    $staffId = $_GET['staffId'] ?? null;
    
    $sql = "SELECT * FROM payroll_records WHERE 1=1";
    $params = [];
    if ($month) {
        $sql .= " AND month = ?";
        $params[] = $month;
    }
    if ($staffId) {
        $sql .= " AND staff_id = ?";
        $params[] = $staffId;
    }
    $sql .= " ORDER BY month, staff_id";
    
    $stmt = $pdo->prepare($sql);
    $stmt->execute($params);
    $rows = $stmt->fetchAll();
    // CamelCase
    $result = [];
    foreach ($rows as $row) {
        $item = [];
        foreach ($row as $key => $value) {
            $camelKey = str_replace('_', '', lcfirst(ucwords($key, '_')));
            $item[$camelKey] = $value;
        }
        $result[] = $item;
    }
    jsonResponse($result);
}

function handleLogin($pdo, $data) {
    $email = $data['email'] ?? '';
    $password = $data['password'] ?? '';
    
    if (empty($email) || empty($password)) {
        jsonResponse(['error' => 'Email and password required'], 400);
    }
    
    // Try SELECT with role_id — fall back gracefully if column doesn't exist yet
    try {
        $stmt = $pdo->prepare("SELECT id, first_name, last_name, email, role, role_id, password FROM staff WHERE email = ?");
        $stmt->execute([$email]);
    } catch (PDOException $e) {
        // role_id column might not exist on older DB installs
        $stmt = $pdo->prepare("SELECT id, first_name, last_name, email, role, password FROM staff WHERE email = ?");
        $stmt->execute([$email]);
    }
    $staff = $stmt->fetch();
    
    if ($staff) {
        $storedPassword = $staff['password'];
        // Only allow login if password is set (non-null, non-empty) AND matches
        if ($storedPassword !== null && $storedPassword !== '' && $storedPassword === $password) {
            // Fetch permissions from roles table
            $permissions = [];
            $roleId = $staff['role_id'] ?? '';
            if (!empty($roleId)) {
                try {
                    $roleStmt = $pdo->prepare("SELECT permissions FROM roles WHERE id = ?");
                    $roleStmt->execute([$roleId]);
                    $roleRow = $roleStmt->fetch();
                    if ($roleRow && $roleRow['permissions']) {
                        $decoded = json_decode($roleRow['permissions'], true);
                        $permissions = is_array($decoded) ? $decoded : [];
                    }
                } catch (PDOException $e) {
                    // roles table might not exist yet — continue with empty permissions
                }
            }
            jsonResponse([
                'success' => true,
                'user' => [
                    'id' => $staff['id'],
                    'firstName' => $staff['first_name'],
                    'lastName' => $staff['last_name'],
                    'email' => $staff['email'],
                    'role' => $staff['role'],
                    'roleId' => $roleId,
                    'permissions' => $permissions
                ]
            ]);
        } else {
            jsonResponse(['error' => 'Invalid credentials'], 401);
        }
    } else {
        jsonResponse(['error' => 'Invalid credentials'], 401);
    }
}
?>