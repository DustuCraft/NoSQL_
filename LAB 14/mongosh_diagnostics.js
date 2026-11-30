// ===== НЕ для PyCharm! Эти команды вставляются вручную в окно mongosh (терминал), по одной =====
// mongosh: этап 3 (вариант 13)
db.runCommand({ ping: 1 })
db.serverStatus().connections
db.serverStatus().opcounters
use lab14_monitoring
// ДО индекса (запустите monitor.py без --index или drop индекса):
db.attendance.dropIndexes()
db.attendance.find({source: "lab14", student_id: 7}).explain("executionStats")
// ПОСЛЕ:
db.attendance.createIndex({source: 1, student_id: 1})
db.attendance.find({source: "lab14", student_id: 7}).explain("executionStats")
// сравните totalDocsExamined, totalKeysExamined, стадии COLLSCAN -> IXSCAN
