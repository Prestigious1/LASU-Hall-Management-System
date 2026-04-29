# LASU Hall Booking System - System Design and Logic Analysis

## Chapter 3: Methodology

### 3.1 System Overview

The LASU Hall Booking System is a web-based hall reservation management platform designed for Lagos State University. The system facilitates the booking, management, and administration of university hall resources through a structured workflow that connects students, staff, and administrators in a unified digital environment.

### 3.2 System Components

#### 3.2.1 User Management Component
The system implements a role-based user management architecture with four distinct user categories:
- **Administrators**: System administrators with full access to all modules and configuration settings
- **Staff**: University staff members with hall management and approval capabilities  
- **Students**: Primary end-users who book halls for academic and event purposes
- **External Users**: Non-university affiliated users with limited booking privileges

Each user profile maintains authentication credentials, contact information, departmental affiliation, and verification status. The system enforces role-based access control to ensure appropriate permission levels across all modules.

#### 3.2.2 Hall Management Component
The hall management subsystem handles the cataloging and availability of university halls through:
- **Hall Types**: Lecture halls, examination halls, seminar rooms, event halls, and conference halls
- **Hall Attributes**: Capacity, faculty assignment, building location, descriptive metadata, and pricing structures
- **Facility Management**: Associated amenities (projectors, sound systems, etc.) with individual pricing
- **Visual Documentation**: Image galleries for each hall facility
- **Bookmarking System**: User-driven favorites for quick access to preferred venues

#### 3.2.3 Reservation System Component
The reservation engine manages the complete booking lifecycle:
- **Booking Purposes**: Lecture sessions, examinations, events, and meetings
- **Duration Types**: Minute-based, hour-based, and full-day reservations
- **Status Workflow**: Pending → Approved/Rejected → Completed (with Cancelled as terminal state)
- **Capacity Validation**: Automatic enforcement of hall capacity limits
- **Conflict Detection**: Overlap prevention for same hall/date/time combinations
- **Coupon Integration**: Discount codes with percentage or fixed-amount reductions
- **Damage Tracking**: Post-event damage reports linked to reservations
- **Penalty Management**: Financial penalties for policy violations

#### 3.2.4 Payment Processing Component
The payment subsystem handles financial transactions through:
- **Payment Statuses**: Pending, Paid, and Failed states
- **Payment Methods**: Card payments and bank transfers
- **Provider Integration**: External payment gateway with fallback test modes
- **Transaction Verification**: Server-side confirmation of payment authenticity
- **Multi-purpose Payments**: Reservation fees, damage charges, and penalty settlements
- **Invoice Generation**: PDF receipt creation for completed transactions

#### 3.2.5 Notification System Component
The communication subsystem ensures information flow through:
- **User Notifications**: Individual alerts for booking updates, payment confirmations, and admin replies
- **Broadcast Messages**: Mass communications targeted by user role
- **Read State Tracking**: Unread/read status management
- **Contact Message System**: Public inquiry handling with admin response capabilities
- **Audit Logging**: System-wide action tracking for accountability

### 3.3 User Flow Analysis

#### 3.3.1 Registration and Profile Setup
**Input**: User provides authentication details, role selection, departmental information, and contact data  
**Process**: System validates uniqueness of email, creates user account with specified role, and sets verification status  
**Output**: Active user account with profile image placeholder and initial verification state

#### 3.3.2 Hall Discovery and Selection
**Input**: User browses hall listings with filters for type, faculty, building, and capacity  
**Process**: System queries active halls, applies filters, calculates availability based on existing reservations, and presents visual gallery  
**Output**: Filtered hall list with pricing, capacity indicators, and bookmark toggles

#### 3.3.3 Reservation Submission
**Input**: User selects hall, specifies date, start/end times, purpose, attendees count, and optional facilities  
**Process**: 
1. System validates time logic (end > start)
2. Checks hall capacity against attendees
3. Detects scheduling conflicts with existing reservations
4. Verifies user has no unpaid damages/penalties
5. Calculates total cost (hall rental + selected facilities - coupon discounts)
6. Generates unique booking reference
7. Sets status to "Pending"  
**Output**: Reservation record with booking reference, calculated total, and pending approval status

#### 3.3.4 Payment Processing
**Input**: User initiates payment for pending reservation with amount display  
**Process**: 
1. System initializes external payment transaction with amount conversion
2. Generates payment reference and access credentials
3. Redirects user to payment provider authorization
4. Payment provider processes card/bank transfer
5. System verifies transaction server-side via provider API
6. Updates payment status to "PAID"
7. Automatically transitions reservation to "APPROVED"  
**Output**: Confirmed payment record, approved reservation, and PDF invoice generation

#### 3.3.5 Notification Reception
**Input**: System events (booking approval, payment confirmation, admin replies)  
**Process**: System creates Notification objects with title, message, user assignment, and unread flag  
**Output**: Real-time notification count in user dashboard, inbox with read/unread states, and email alerts

### 3.4 Admin Flow Analysis

#### 3.4.1 Hall and Facility Management
**Input**: Admin creates/edits halls with type, capacity, location, pricing, and image uploads  
**Process**: System validates capacity constraints, stores images in media storage, and activates/deactivates halls  
**Output**: Updated hall catalog with gallery images and facility associations

#### 3.4.2 Reservation Approval Workflow
**Input**: Admin reviews pending reservations with user details, hall information, and cost breakdown  
**Process**: 
1. Admin examines booking purpose, attendee count, and timing
2. Verifies hall availability and capacity compliance
3. Approves or rejects with optional feedback
4. System sends notification to user on decision
5. Approved reservations await payment; rejected ones are archived  
**Output**: Updated reservation status, user notification, and audit log entry

#### 3.4.3 Damage and Penalty Management
**Input**: Admin creates damage reports post-event with description and amount  
**Process**: System links damage to reservation/user, notifies user, and tracks payment status  
**Output**: Damage record with payment flag, user penalty assessment, and notification alert

#### 3.4.4 Contact Message Response
**Input**: Admin replies to public contact messages via admin interface  
**Process**: 
1. Admin composes reply in contact message admin interface
2. System detects reply modification on save
3. Maps message email to User model
4. Creates Notification with reply content and title
5. Sets notification as unread  
**Output**: User receives notification with admin's reply, contact message marked with reply text

#### 3.4.5 Broadcast Communications
**Input**: Admin creates announcements with title, content, optional media, and role targeting  
**Process**: System publishes announcement, displays on dashboards, and optionally filters by user role  
**Output**: Broadcast message visible to targeted user segments with publication status control

### 3.5 System Design by Feature

#### 3.5.1 Hall Booking Feature
**Input**: User authentication, hall selection, date/time range, purpose, attendees, facilities  
**Process**: 
1. Authentication verification and role validation
2. Hall availability query (exclude cancelled/rejected)
3. Conflict detection algorithm (time overlap check)
4. Capacity validation (attendees ≤ hall capacity)
5. Cost calculation engine (duration × rate + facilities - discounts)
6. Coupon validation (active, unexpired, usage limit)
7. Reservation persistence with unique reference generation
8. Audit logging of booking action  
**Output**: Reservation object (Pending status), booking reference, total cost display, and confirmation page

#### 3.5.2 Payment Processing Feature
**Input**: Pending reservation, calculated amount, user email  
**Process**: 
1. Amount conversion (local currency → payment gateway format)
2. Transaction initialization with payment provider API
3. Authorization URL generation
4. Callback URL configuration for payment provider return
5. Server-side verification post-payment
6. Amount matching (payment provider vs. system calculation)
7. Payment status update (Pending → Paid)
8. Reservation status update (Pending → Approved)
9. Invoice PDF generation  
**Output**: Verified payment record, approved reservation, downloadable invoice, and success notification

#### 3.5.3 Notification Delivery Feature
**Input**: Trigger event (booking update, payment, admin reply), target user, message content  
**Process**: 
1. Event detection (save operations, status changes)
2. User mapping (email → User model for contact replies)
3. Notification object creation with title, message, timestamp
4. Unread flag initialization
5. Dashboard count update
6. Inbox population with newest first ordering  
**Output**: Notification in user inbox, unread count badge, and optional email delivery

### 3.6 High-Level Architecture

#### 3.6.1 Frontend Layer
- **Technology**: HTML5, CSS3, JavaScript (Bootstrap-based responsive design)
- **Templates**: Server-side rendered templates with template tag processing
- **Styling**: Custom CSS with Bootstrap framework integration
- **Interactivity**: JavaScript for form validation, dynamic UI updates, and rich text editing
- **Responsiveness**: Mobile-friendly design with collapsible navigation and adaptive layouts

#### 3.6.2 Backend Layer
- **Framework**: Python web framework with MVC-inspired architecture
- **Architecture**: Modular application structure (core, users, hall, reservations, payments, notifications, reports)
- **Authentication**: Built-in authentication system extended with custom User model
- **Admin Interface**: Themed administrative interface for management operations

#### 3.6.3 Database Layer
- **Engine**: Relational database management system (configurable for different backends)
- **ORM**: Object-relational mapping for database abstraction and query optimization
- **Models**: Relational schema with foreign key relationships and many-to-many through tables
- **Migrations**: Version-controlled schema evolution with migration system
- **Indexes**: Performance-optimized fields (hall+date+time, user+date, status)

#### 3.6.4 API and Integration Layer
- **Payment Gateway**: External payment provider API integration for card/bank transfer processing
- **Email Service**: Email delivery service with configurable provider fallbacks
- **Media Handling**: File uploads for hall images, profile pictures, and announcements
- **Static Assets**: CSS, JavaScript, and images served via static file system

### 3.7 System Workflow Description

The LASU Hall Booking System operates on a workflow-driven architecture where each user role interacts with specific system modules through defined pathways:

**Primary User Workflow**:
Student/External User → Registration → Hall Browsing → Reservation Creation → Payment Processing → Booking Confirmation → Notification Reception

**Administrative Workflow**:
Admin/Staff → Hall Management → Reservation Review → Approval/Rejection → Damage Assessment → Penalty Assignment → User Communication

**System Integrity Workflow**:
Event Completion → Damage Inspection → Report Generation → Payment Tracking → Audit Logging → Notification Dispatch

The system maintains data consistency through relational database relationships, ensuring that reservations link to valid halls and users, payments connect to reservations, and notifications target authenticated users. The workflow enforces business rules such as preventing bookings for users with unpaid penalties, blocking overlapping reservations, and requiring payment before final approval.

### 3.8 Text-Based Flowchart

```
[User Registration]
       ↓
[Hall Browsing & Filtering]
       ↓
[Reservation Creation] → [Validation: Capacity, Conflict, Penalties]
       ↓
[Pending Reservation] → [Admin Review]
       ↓                           ↓
[Approved]                 [Rejected]
       ↓                           ↓
[Payment Initiation]        [User Notified]
       ↓
[Payment Gateway] → [Verification]
       ↓
[Payment Confirmed] → [Reservation Approved]
       ↓
[Invoice Generated] → [User Notified]
       ↓
[Event Held]
       ↓
[Damage Check] → [Damage Report?]
       ↓                    ↓
[Completed]          [Penalty Assessed] → [Payment] → [Resolved]
```

### 3.9 Entities and Relationships (ERD)

**Core Entities**:
1. **User** (with roles: Admin, Staff, Student, External)
   - Attributes: username, email, phone, role, department, profile image, verification status, block status

2. **Hall** (with types: Lecture, Exam, Seminar, Event, Conference)
   - Attributes: name, type, capacity, faculty, building, location, description, image, price/hour, active status

3. **Facility** (amenities like projectors, sound systems)
   - Attributes: name, price, active status

4. **Reservation** (booking record)
   - Attributes: user, hall, event name, purpose, attendees, date, start/end time, duration type, status, booking reference, total cost, coupon, discount

5. **Payment** (financial transaction)
   - Attributes: user, reservation, damage report, penalty, amount, status, method, provider, currency, references, metadata

6. **Notification** (user alert)
   - Attributes: user, title, message, is_read flag, timestamp

7. **ContactMessage** (public inquiry)
   - Attributes: name, email, subject, message, admin reply, timestamp

8. **Announcement** (broadcast message)
   - Attributes: title, content, image, video, publication status, timestamp

9. **Coupon** (discount code)
   - Attributes: code, discount type, value, active status, expiry, usage limit, used count

10. **DamageReport** (post-event damage)
    - Attributes: user, reservation, description, amount, payment status, forgiveness status

11. **Penalty** (user penalty)
    - Attributes: title, description, amount, user, reservation, payment status, forgiveness status

**Key Relationships**:
- User ↔ Reservation (One-to-Many)
- Hall ↔ Reservation (One-to-Many)
- Reservation ↔ Payment (One-to-Many)
- User ↔ Payment (One-to-Many)
- User ↔ Notification (One-to-Many)
- Hall ↔ Facility (Many-to-Many via HallFacility)
- Reservation ↔ Facility (Many-to-Many via ReservationFacility)
- User ↔ ContactMessage (via email mapping)
- Reservation ↔ Coupon (Many-to-One)
- User ↔ DamageReport (One-to-Many)
- User ↔ Penalty (One-to-Many)
- Reservation ↔ DamageReport (One-to-One)
- Reservation ↔ Penalty (One-to-One)

### 3.10 Summary

The LASU Hall Booking System represents a comprehensive digital solution for university hall management, integrating user management, resource booking, financial processing, and communication systems into a unified platform. The system's design emphasizes workflow integrity, role-based access control, and automated notification delivery. Through its modular architecture, the platform supports scalable hall management while maintaining data consistency and audit trails. The combination of automated validation rules, external payment integration, and multi-channel notifications creates a robust ecosystem for managing university hall resources efficiently.