"""Clearly labelled demo dataset for EcoRide (PES University Hackathon Demo).

Important:
- Demo data is ONLY loaded when explicitly invoked (initial setup or when the
  user clicks 'Reset Demo Data' in the UI).
- Normal app restarts NEVER overwrite existing user data with demo records.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from modules.storage import save_all_data


def get_demo_dataset() -> dict[str, list[dict[str, Any]]]:
    """Return a rich, realistic, clearly labelled demo dataset for EcoRide."""
    bikes: list[dict[str, Any]] = [
        {"bike_id": "BK-101", "model": "Ather 450X Gen 3", "category": "Electric Bike", "price_per_hour": 140.00, "status": "Available"},
        {"bike_id": "BK-102", "model": "Hero Lectro C5X", "category": "Electric Bike", "price_per_hour": 90.00, "status": "Rented"},
        {"bike_id": "BK-103", "model": "Honda Activa 6G", "category": "Gearless Scooter", "price_per_hour": 110.00, "status": "Booked"},
        {"bike_id": "BK-104", "model": "TVS Ntorq 125", "category": "Gearless Scooter", "price_per_hour": 120.00, "status": "Available"},
        {"bike_id": "BK-105", "model": "Trek Marlin 6", "category": "Mountain Bike", "price_per_hour": 100.00, "status": "Available"},
        {"bike_id": "BK-106", "model": "Firefox Bad Attitude 8", "category": "Mountain Bike", "price_per_hour": 85.00, "status": "Maintenance"},
        {"bike_id": "BK-107", "model": "Btwin Riverside 120", "category": "Hybrid", "price_per_hour": 70.00, "status": "Available"},
        {"bike_id": "BK-108", "model": "Giant Escape 3", "category": "Hybrid", "price_per_hour": 95.00, "status": "Available"},
        {"bike_id": "BK-109", "model": "Montra Trance Pro", "category": "City Commuter", "price_per_hour": 60.00, "status": "Available"},
        {"bike_id": "BK-110", "model": "Hero Sprint Pro", "category": "City Commuter", "price_per_hour": 55.00, "status": "Booked"},
        {"bike_id": "BK-111", "model": "Ola S1 Air", "category": "Electric Bike", "price_per_hour": 130.00, "status": "Available"},
        {"bike_id": "BK-112", "model": "Scott Speedster 40", "category": "Road Bike", "price_per_hour": 150.00, "status": "Maintenance"},
    ]

    customers: list[dict[str, Any]] = [
        {"customer_id": "CUS-101", "full_name": "Aarav Sharma [DEMO]", "phone": "9845011223", "email": "aarav.sharma@example.com", "created_at": "2026-09-02 09:30"},
        {"customer_id": "CUS-102", "full_name": "Diya Nair [DEMO]", "phone": "9880122334", "email": "diya.nair@example.com", "created_at": "2026-09-10 11:15"},
        {"customer_id": "CUS-103", "full_name": "Rohan Kulkarni [DEMO]", "phone": "9900233445", "email": "rohan.k@example.com", "created_at": "2026-09-18 14:20"},
        {"customer_id": "CUS-104", "full_name": "Sneha Reddy [DEMO]", "phone": "9740344556", "email": "sneha.reddy@example.com", "created_at": "2026-10-01 10:05"},
        {"customer_id": "CUS-105", "full_name": "Vikram Rao [DEMO]", "phone": "9632455667", "email": "vikram.rao@example.com", "created_at": "2026-10-12 16:40"},
        {"customer_id": "CUS-106", "full_name": "Meera Iyer [DEMO]", "phone": "9535566778", "email": "meera.iyer@example.com", "created_at": "2026-11-03 08:50"},
        {"customer_id": "CUS-107", "full_name": "Kabir Verma [DEMO]", "phone": "9448677889", "email": "", "created_at": "2026-11-19 13:10"},
        {"customer_id": "CUS-108", "full_name": "Ananya Joshi [DEMO]", "phone": "9844788990", "email": "ananya.joshi@example.com", "created_at": "2026-12-02 12:00"},
    ]

    # Dates span Sep–Dec 2026 for rich monthly analytics charts.
    bookings: list[dict[str, Any]] = [
        {"booking_id": "BKG-1001", "customer_id": "CUS-101", "bike_id": "BK-101", "start_time": "2026-09-05 09:00", "duration_hours": 3.0, "end_time": "2026-09-05 12:00", "hourly_rate": 140.00, "estimated_charge": 420.00, "status": "Completed", "notes": "Demo ride around Outer Ring Road", "created_at": "2026-09-04 18:00", "updated_at": "2026-09-05 12:05"},
        {"booking_id": "BKG-1002", "customer_id": "CUS-102", "bike_id": "BK-104", "start_time": "2026-09-12 14:00", "duration_hours": 4.0, "end_time": "2026-09-12 18:00", "hourly_rate": 120.00, "estimated_charge": 480.00, "status": "Completed", "notes": "Weekend city errand", "created_at": "2026-09-11 20:00", "updated_at": "2026-09-12 18:10"},
        {"booking_id": "BKG-1003", "customer_id": "CUS-103", "bike_id": "BK-105", "start_time": "2026-09-20 06:30", "duration_hours": 5.0, "end_time": "2026-09-20 11:30", "hourly_rate": 100.00, "estimated_charge": 500.00, "status": "Completed", "notes": "Turahalli trail ride", "created_at": "2026-09-19 19:15", "updated_at": "2026-09-20 11:35"},
        {"booking_id": "BKG-1004", "customer_id": "CUS-101", "bike_id": "BK-101", "start_time": "2026-10-03 10:00", "duration_hours": 2.0, "end_time": "2026-10-03 12:00", "hourly_rate": 140.00, "estimated_charge": 280.00, "status": "Completed", "notes": "Campus to Banashankari", "created_at": "2026-10-02 21:00", "updated_at": "2026-10-03 12:02"},
        {"booking_id": "BKG-1005", "customer_id": "CUS-104", "bike_id": "BK-103", "start_time": "2026-10-10 11:00", "duration_hours": 3.0, "end_time": "2026-10-10 14:00", "hourly_rate": 110.00, "estimated_charge": 330.00, "status": "Completed", "notes": "Jayanagar shopping trip", "created_at": "2026-10-09 17:30", "updated_at": "2026-10-10 14:05"},
        {"booking_id": "BKG-1006", "customer_id": "CUS-105", "bike_id": "BK-104", "start_time": "2026-10-15 16:00", "duration_hours": 2.5, "end_time": "2026-10-15 18:30", "hourly_rate": 120.00, "estimated_charge": 300.00, "status": "Cancelled", "notes": "Cancellation reason: Rain forecast", "created_at": "2026-10-14 14:00", "updated_at": "2026-10-15 13:00"},
        {"booking_id": "BKG-1007", "customer_id": "CUS-102", "bike_id": "BK-111", "start_time": "2026-10-22 08:30", "duration_hours": 4.0, "end_time": "2026-10-22 12:30", "hourly_rate": 130.00, "estimated_charge": 520.00, "status": "Completed", "notes": "Client meeting commute", "created_at": "2026-10-21 15:40", "updated_at": "2026-10-22 12:35"},
        {"booking_id": "BKG-1008", "customer_id": "CUS-101", "bike_id": "BK-101", "start_time": "2026-11-04 09:30", "duration_hours": 3.5, "end_time": "2026-11-04 13:00", "hourly_rate": 140.00, "estimated_charge": 490.00, "status": "Completed", "notes": "Electric city loop", "created_at": "2026-11-03 19:00", "updated_at": "2026-11-04 13:10"},
        {"booking_id": "BKG-1009", "customer_id": "CUS-106", "bike_id": "BK-107", "start_time": "2026-11-09 07:00", "duration_hours": 2.0, "end_time": "2026-11-09 09:00", "hourly_rate": 70.00, "estimated_charge": 140.00, "status": "Completed", "notes": "Morning fitness ride", "created_at": "2026-11-08 21:00", "updated_at": "2026-11-09 09:05"},
        {"booking_id": "BKG-1010", "customer_id": "CUS-104", "bike_id": "BK-104", "start_time": "2026-11-16 13:00", "duration_hours": 3.0, "end_time": "2026-11-16 16:00", "hourly_rate": 120.00, "estimated_charge": 360.00, "status": "Completed", "notes": "College fest logistics", "created_at": "2026-11-15 18:20", "updated_at": "2026-11-16 16:05"},
        {"booking_id": "BKG-1011", "customer_id": "CUS-107", "bike_id": "BK-109", "start_time": "2026-11-24 10:00", "duration_hours": 4.0, "end_time": "2026-11-24 14:00", "hourly_rate": 60.00, "estimated_charge": 240.00, "status": "Completed", "notes": "Payment pending demo record", "created_at": "2026-11-23 16:00", "updated_at": "2026-11-24 14:05"},
        {"booking_id": "BKG-1012", "customer_id": "CUS-102", "bike_id": "BK-101", "start_time": "2026-12-03 10:00", "duration_hours": 2.0, "end_time": "2026-12-03 12:00", "hourly_rate": 140.00, "estimated_charge": 280.00, "status": "Completed", "notes": "Morning campus run", "created_at": "2026-12-02 20:10", "updated_at": "2026-12-03 12:04"},
        {"booking_id": "BKG-1013", "customer_id": "CUS-103", "bike_id": "BK-105", "start_time": "2026-12-08 06:00", "duration_hours": 4.0, "end_time": "2026-12-08 10:00", "hourly_rate": 100.00, "estimated_charge": 400.00, "status": "Completed", "notes": "Weekend hill trail", "created_at": "2026-12-07 19:00", "updated_at": "2026-12-08 10:08"},
        {"booking_id": "BKG-1014", "customer_id": "CUS-108", "bike_id": "BK-111", "start_time": "2026-12-14 14:00", "duration_hours": 3.0, "end_time": "2026-12-14 17:00", "hourly_rate": 130.00, "estimated_charge": 390.00, "status": "Completed", "notes": "Afternoon city tour", "created_at": "2026-12-13 17:45", "updated_at": "2026-12-14 17:05"},
        {"booking_id": "BKG-1015", "customer_id": "CUS-105", "bike_id": "BK-102", "start_time": "2026-12-23 11:00", "duration_hours": 5.0, "end_time": "2026-12-23 16:00", "hourly_rate": 90.00, "estimated_charge": 450.00, "status": "Active", "notes": "Currently out on rental", "created_at": "2026-12-23 09:30", "updated_at": "2026-12-23 11:00"},
        {"booking_id": "BKG-1016", "customer_id": "CUS-101", "bike_id": "BK-103", "start_time": "2026-12-24 09:00", "duration_hours": 3.0, "end_time": "2026-12-24 12:00", "hourly_rate": 110.00, "estimated_charge": 330.00, "status": "Confirmed", "notes": "Upcoming morning booking", "created_at": "2026-12-22 18:10", "updated_at": "2026-12-22 18:10"},
        {"booking_id": "BKG-1017", "customer_id": "CUS-106", "bike_id": "BK-110", "start_time": "2026-12-25 10:00", "duration_hours": 2.0, "end_time": "2026-12-25 12:00", "hourly_rate": 55.00, "estimated_charge": 110.00, "status": "Confirmed", "notes": "Holiday campus ride", "created_at": "2026-12-23 08:20", "updated_at": "2026-12-23 08:20"},
    ]

    transactions: list[dict[str, Any]] = [
        {"transaction_id": "TXN-1001", "booking_id": "BKG-1001", "customer_id": "CUS-101", "bike_id": "BK-101", "amount": 420.00, "payment_status": "Paid", "payment_method": "UPI", "transaction_date": "2026-09-05 12:05", "notes": "Rental completed (Paid)."},
        {"transaction_id": "TXN-1002", "booking_id": "BKG-1002", "customer_id": "CUS-102", "bike_id": "BK-104", "amount": 480.00, "payment_status": "Paid", "payment_method": "Card", "transaction_date": "2026-09-12 18:10", "notes": "Rental completed (Paid)."},
        {"transaction_id": "TXN-1003", "booking_id": "BKG-1003", "customer_id": "CUS-103", "bike_id": "BK-105", "amount": 500.00, "payment_status": "Paid", "payment_method": "UPI", "transaction_date": "2026-09-20 11:35", "notes": "Rental completed (Paid)."},
        {"transaction_id": "TXN-1004", "booking_id": "BKG-1004", "customer_id": "CUS-101", "bike_id": "BK-101", "amount": 280.00, "payment_status": "Paid", "payment_method": "Cash", "transaction_date": "2026-10-03 12:02", "notes": "Rental completed (Paid)."},
        {"transaction_id": "TXN-1005", "booking_id": "BKG-1005", "customer_id": "CUS-104", "bike_id": "BK-103", "amount": 330.00, "payment_status": "Paid", "payment_method": "UPI", "transaction_date": "2026-10-10 14:05", "notes": "Rental completed (Paid)."},
        {"transaction_id": "TXN-1006", "booking_id": "BKG-1006", "customer_id": "CUS-105", "bike_id": "BK-104", "amount": 300.00, "payment_status": "Failed", "payment_method": "UPI", "transaction_date": "2026-10-15 13:00", "notes": "Booking cancelled — no charge realised."},
        {"transaction_id": "TXN-1007", "booking_id": "BKG-1007", "customer_id": "CUS-102", "bike_id": "BK-111", "amount": 520.00, "payment_status": "Paid", "payment_method": "Net Banking", "transaction_date": "2026-10-22 12:35", "notes": "Rental completed (Paid)."},
        {"transaction_id": "TXN-1008", "booking_id": "BKG-1008", "customer_id": "CUS-101", "bike_id": "BK-101", "amount": 490.00, "payment_status": "Paid", "payment_method": "UPI", "transaction_date": "2026-11-04 13:10", "notes": "Rental completed (Paid)."},
        {"transaction_id": "TXN-1009", "booking_id": "BKG-1009", "customer_id": "CUS-106", "bike_id": "BK-107", "amount": 140.00, "payment_status": "Paid", "payment_method": "Cash", "transaction_date": "2026-11-09 09:05", "notes": "Rental completed (Paid)."},
        {"transaction_id": "TXN-1010", "booking_id": "BKG-1010", "customer_id": "CUS-104", "bike_id": "BK-104", "amount": 360.00, "payment_status": "Paid", "payment_method": "Card", "transaction_date": "2026-11-16 16:05", "notes": "Rental completed (Paid)."},
        {"transaction_id": "TXN-1011", "booking_id": "BKG-1011", "customer_id": "CUS-107", "bike_id": "BK-109", "amount": 240.00, "payment_status": "Pending", "payment_method": "UPI", "transaction_date": "2026-11-24 14:05", "notes": "Awaiting UPI settlement (excluded from revenue)."},
        {"transaction_id": "TXN-1012", "booking_id": "BKG-1012", "customer_id": "CUS-102", "bike_id": "BK-101", "amount": 280.00, "payment_status": "Paid", "payment_method": "UPI", "transaction_date": "2026-12-03 12:04", "notes": "Rental completed (Paid)."},
        {"transaction_id": "TXN-1013", "booking_id": "BKG-1013", "customer_id": "CUS-103", "bike_id": "BK-105", "amount": 400.00, "payment_status": "Paid", "payment_method": "Card", "transaction_date": "2026-12-08 10:08", "notes": "Rental completed (Paid)."},
        {"transaction_id": "TXN-1014", "booking_id": "BKG-1014", "customer_id": "CUS-108", "bike_id": "BK-111", "amount": 390.00, "payment_status": "Paid", "payment_method": "UPI", "transaction_date": "2026-12-14 17:05", "notes": "Rental completed (Paid)."},
        {"transaction_id": "TXN-1015", "booking_id": "BKG-1015", "customer_id": "CUS-105", "bike_id": "BK-102", "amount": 450.00, "payment_status": "Pending", "payment_method": "UPI", "transaction_date": "2026-12-23 11:00", "notes": "Awaiting completion/payment."},
        {"transaction_id": "TXN-1016", "booking_id": "BKG-1016", "customer_id": "CUS-101", "bike_id": "BK-103", "amount": 330.00, "payment_status": "Pending", "payment_method": "", "transaction_date": "2026-12-22 18:10", "notes": "Awaiting completion/payment."},
        {"transaction_id": "TXN-1017", "booking_id": "BKG-1017", "customer_id": "CUS-106", "bike_id": "BK-110", "amount": 110.00, "payment_status": "Pending", "payment_method": "", "transaction_date": "2026-12-23 08:20", "notes": "Awaiting completion/payment."},
    ]

    return {
        "bikes": bikes,
        "customers": customers,
        "bookings": bookings,
        "transactions": transactions,
    }


def reset_to_demo_data(data_dir: Path | str | None = None) -> dict[str, list[dict[str, Any]]]:
    """Explicitly overwrite the four data files with the fresh demo dataset."""
    demo = get_demo_dataset()
    save_all_data(
        bikes=demo["bikes"],
        customers=demo["customers"],
        bookings=demo["bookings"],
        transactions=demo["transactions"],
        data_dir=data_dir,
    )
    return demo
