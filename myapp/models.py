from django.db import models
from django.contrib.auth.models import AbstractUser
from django.core.validators import MinValueValidator


# ==========================================
# LOGIN
# ==========================================

class Login(AbstractUser):

    user_type = models.CharField(max_length=50, blank=True)

    # Do not store actual passwords in this field.
    view_pass = models.CharField(max_length=255, blank=True)

    def __str__(self):
        return self.username


# ==========================================
# USER REGISTRATION
# ==========================================

class UserRegistration(models.Model):

    login = models.OneToOneField(
        Login,
        on_delete=models.CASCADE,
        related_name='user_profile'
    )

    name = models.CharField(max_length=100)
    email = models.EmailField(unique=True)
    phone = models.CharField(max_length=15)
    address = models.TextField(blank=True)

    profile_image = models.ImageField(
        upload_to='user_profiles/',
        blank=True,
        null=True
    )

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return self.name


# ==========================================
# CATEGORY
# ==========================================

class Category(models.Model):

    CATEGORY_TYPE_CHOICES = [
        ('income', 'Income'),
        ('expense', 'Expense'),
    ]

    name = models.CharField(max_length=100)

    category_type = models.CharField(
        max_length=20,
        choices=CATEGORY_TYPE_CHOICES
    )

    description = models.TextField(blank=True)

    icon = models.CharField(max_length=100, blank=True)

    color = models.CharField(max_length=20, blank=True)

    is_active = models.BooleanField(default=True)

    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.name


# ==========================================
# TRANSACTION
# ==========================================

class Transaction(models.Model):

    TRANSACTION_TYPE_CHOICES = [
        ('income', 'Income'),
        ('expense', 'Expense'),
    ]

    PAYMENT_METHOD_CHOICES = [
        ('cash', 'Cash'),
        ('upi', 'UPI'),
        ('card', 'Debit/Credit Card'),
        ('bank', 'Bank Transfer'),
        ('wallet', 'Digital Wallet'),
        ('other', 'Other'),
    ]

    user = models.ForeignKey(
        UserRegistration,
        on_delete=models.CASCADE,
        related_name='transactions'
    )

    category = models.ForeignKey(
        Category,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='transactions'
    )

    transaction_type = models.CharField(
        max_length=20,
        choices=TRANSACTION_TYPE_CHOICES
    )

    title = models.CharField(max_length=150)

    amount = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        validators=[MinValueValidator(0.01)]
    )

    payment_method = models.CharField(
        max_length=20,
        choices=PAYMENT_METHOD_CHOICES,
        default='cash'
    )

    transaction_date = models.DateField()

    description = models.TextField(blank=True)

    receipt = models.FileField(
        upload_to='transaction_receipts/',
        blank=True,
        null=True
    )

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"{self.title} - {self.amount}"



# ==========================================
# BUDGET
# ==========================================

class Budget(models.Model):

    STATUS_CHOICES = [
        ('active', 'Active'),
        ('completed', 'Completed'),
        ('inactive', 'Inactive'),
    ]

    user = models.ForeignKey(
        UserRegistration,
        on_delete=models.CASCADE,
        related_name='budgets'
    )

    category = models.ForeignKey(
        Category,
        on_delete=models.CASCADE,
        related_name='budgets'
    )

    budget_name = models.CharField(max_length=150)

    budget_amount = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        validators=[MinValueValidator(0.01)]
    )

    start_date = models.DateField()
    end_date = models.DateField()

    status = models.CharField(
        max_length=20,
        choices=STATUS_CHOICES,
        default='active'
    )

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return self.budget_name


# ==========================================
# SAVINGS GOAL
# ==========================================

class SavingsGoal(models.Model):

    STATUS_CHOICES = [
        ('active', 'Active'),
        ('completed', 'Completed'),
        ('cancelled', 'Cancelled'),
    ]

    user = models.ForeignKey(
        UserRegistration,
        on_delete=models.CASCADE,
        related_name='savings_goals'
    )

    goal_name = models.CharField(max_length=150)

    target_amount = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        validators=[MinValueValidator(0.01)]
    )

    current_amount = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=0
    )

    target_date = models.DateField(null=True, blank=True)

    description = models.TextField(blank=True)

    status = models.CharField(
        max_length=20,
        choices=STATUS_CHOICES,
        default='active'
    )

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return self.goal_name


# ==========================================
# RECURRING TRANSACTION
# ==========================================

class RecurringTransaction(models.Model):

    FREQUENCY_CHOICES = [
        ('daily', 'Daily'),
        ('weekly', 'Weekly'),
        ('monthly', 'Monthly'),
        ('yearly', 'Yearly'),
    ]

    TRANSACTION_TYPE_CHOICES = [
        ('income', 'Income'),
        ('expense', 'Expense'),
    ]

    user = models.ForeignKey(
        UserRegistration,
        on_delete=models.CASCADE,
        related_name='recurring_transactions'
    )

    category = models.ForeignKey(
        Category,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='recurring_transactions'
    )

    title = models.CharField(max_length=150)

    amount = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        validators=[MinValueValidator(0.01)]
    )

    transaction_type = models.CharField(
        max_length=20,
        choices=TRANSACTION_TYPE_CHOICES
    )

    frequency = models.CharField(
        max_length=20,
        choices=FREQUENCY_CHOICES
    )

    start_date = models.DateField()
    end_date = models.DateField(null=True, blank=True)

    is_active = models.BooleanField(default=True)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return self.title


# ==========================================
# NOTIFICATION
# ==========================================

class Notification(models.Model):

    NOTIFICATION_TYPE_CHOICES = [
        ('budget_warning', 'Budget Warning'),
        ('budget_exceeded', 'Budget Exceeded'),
        ('savings', 'Savings Goal Update'),
        ('transaction', 'Transaction Reminder'),
        ('general', 'General Notification'),
    ]

    user = models.ForeignKey(
        UserRegistration,
        on_delete=models.CASCADE,
        related_name='notifications'
    )

    notification_type = models.CharField(
        max_length=30,
        choices=NOTIFICATION_TYPE_CHOICES
    )

    title = models.CharField(max_length=200)

    message = models.TextField()

    is_read = models.BooleanField(default=False)

    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.title


# ==========================================
# FINANCIAL REPORT
# ==========================================

class FinancialReport(models.Model):

    REPORT_TYPE_CHOICES = [
        ('daily', 'Daily Report'),
        ('weekly', 'Weekly Report'),
        ('monthly', 'Monthly Report'),
        ('yearly', 'Yearly Report'),
        ('custom', 'Custom Date Report'),
    ]

    user = models.ForeignKey(
        UserRegistration,
        on_delete=models.CASCADE,
        related_name='financial_reports'
    )

    report_type = models.CharField(
        max_length=20,
        choices=REPORT_TYPE_CHOICES
    )

    title = models.CharField(max_length=200)

    start_date = models.DateField()
    end_date = models.DateField()

    total_income = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=0
    )

    total_expense = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=0
    )

    total_savings = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=0
    )

    report_file = models.FileField(
        upload_to='financial_reports/',
        blank=True,
        null=True
    )

    generated_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.title
