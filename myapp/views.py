
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib import messages
from django.contrib.auth import authenticate, login as auth_login, logout as auth_logout
from django.db import transaction
from django.db.models import Sum, Count, Q
from django.utils import timezone
from django.http import HttpResponse
from django.core.exceptions import ValidationError
from django.core.validators import validate_email

from datetime import timedelta, date
from decimal import Decimal, InvalidOperation

import csv

from .models import *


# ==========================================
# COMMON HELPER FUNCTIONS
# ==========================================

def check_admin(request):

    if 'userid' not in request.session:
        return False

    if request.session.get('usertype') != 'Admin':
        return False

    return True


def check_user(request):

    if 'userid' not in request.session:
        return False

    if request.session.get('usertype') != 'User':
        return False

    return True


def get_logged_user(request):

    return get_object_or_404(
        Login,
        id=request.session['userid'],
        is_active=True
    )


def get_user_profile(request):

    return get_object_or_404(
        UserRegistration,
        login_id=request.session['userid']
    )


def get_transaction_totals(user, start_date=None, end_date=None):

    transactions = Transaction.objects.filter(user=user)

    if start_date:
        transactions = transactions.filter(
            transaction_date__gte=start_date
        )

    if end_date:
        transactions = transactions.filter(
            transaction_date__lte=end_date
        )

    total_income = transactions.filter(
        transaction_type='income'
    ).aggregate(
        total=Sum('amount')
    )['total'] or Decimal('0.00')

    total_expense = transactions.filter(
        transaction_type='expense'
    ).aggregate(
        total=Sum('amount')
    )['total'] or Decimal('0.00')

    balance = total_income - total_expense

    return {
        'total_income': total_income,
        'total_expense': total_expense,
        'balance': balance
    }


def get_monthly_expense(user):

    today = timezone.localdate()

    return Transaction.objects.filter(
        user=user,
        transaction_type='expense',
        transaction_date__year=today.year,
        transaction_date__month=today.month
    ).aggregate(
        total=Sum('amount')
    )['total'] or Decimal('0.00')


def get_budget_spent(budget):

    return Transaction.objects.filter(
        user=budget.user,
        category=budget.category,
        transaction_type='expense',
        transaction_date__range=[
            budget.start_date,
            budget.end_date
        ]
    ).aggregate(
        total=Sum('amount')
    )['total'] or Decimal('0.00')


def validate_amount(amount):

    try:

        amount = Decimal(amount)

        if amount <= 0:
            raise ValueError

        return amount

    except (InvalidOperation, ValueError, TypeError):

        raise ValueError('Please enter a valid positive amount.')


def get_date_range(request):

    today = timezone.localdate()

    start_date = request.GET.get('start_date')
    end_date = request.GET.get('end_date')

    try:

        start_date = (
            date.fromisoformat(start_date)
            if start_date
            else today.replace(day=1)
        )

        end_date = (
            date.fromisoformat(end_date)
            if end_date
            else today
        )

        if start_date > end_date:
            raise ValueError

        return start_date, end_date

    except ValueError:

        return None, None


# ==========================================
# 1. HOME
# ==========================================

def home(request):

    return render(request, 'home.html')


# ==========================================
# 2. LOGIN
# ==========================================

def login(request):

    if request.method == 'POST':

        username = request.POST.get('username')
        password = request.POST.get('password')

        user = authenticate(
            request,
            username=username,
            password=password
        )

        if user is not None:

            if not user.is_active:

                messages.error(request, 'Your account is inactive.')

                return redirect('/login')

            auth_login(request, user)

            request.session['userid'] = user.id
            request.session['username'] = user.username

            if user.is_superuser or user.user_type == 'Admin':

                request.session['usertype'] = 'Admin'

                return redirect('/admin_home')

            elif user.user_type == 'User':

                request.session['usertype'] = 'User'

                return redirect('/user_home')

            else:

                auth_logout(request)
                request.session.flush()

                messages.error(request, 'Invalid user type.')

                return redirect('/login')

        else:

            messages.error(
                request,
                'Invalid username or password.'
            )

    return render(request, 'login.html')


# ==========================================
# 3. LOGOUT
# ==========================================

def logout(request):

    auth_logout(request)
    request.session.flush()

    return redirect('/')


# ==========================================
# 4. USER REGISTRATION
# ==========================================

def user_registration(request):

    if request.method == 'POST':

        name = request.POST.get('name')
        username = request.POST.get('username')
        email = request.POST.get('email')
        phone = request.POST.get('phone')
        address = request.POST.get('address')

        password = request.POST.get('password')
        confirm_password = request.POST.get('confirm_password')

        profile_image = request.FILES.get('profile_image')

        if not all([name, username, email, phone, password]):

            messages.error(
                request,
                'Please fill all required fields.'
            )

            return redirect('/user_registration')

        try:
            validate_email(email)
        except ValidationError:

            messages.error(request, 'Invalid email address.')

            return redirect('/user_registration')

        if password != confirm_password:

            messages.error(request, 'Passwords do not match.')

            return redirect('/user_registration')

        if Login.objects.filter(username=username).exists():

            messages.error(request, 'Username already exists.')

            return redirect('/user_registration')

        if Login.objects.filter(email=email).exists():

            messages.error(request, 'Email already exists.')

            return redirect('/user_registration')

        if UserRegistration.objects.filter(email=email).exists():

            messages.error(request, 'Email already exists.')

            return redirect('/user_registration')

        with transaction.atomic():

            user = Login.objects.create_user(
                username=username,
                email=email,
                password=password,
                user_type='User'
            )

            UserRegistration.objects.create(
                login=user,
                name=name,
                email=email,
                phone=phone,
                address=address,
                profile_image=profile_image
            )

        messages.success(
            request,
            'Registration completed successfully.'
        )

        return redirect('/login')

    return render(request, 'user_registration.html')


# ==========================================
# 5. ADMIN DASHBOARD
# ==========================================

def admin_home(request):

    if not check_admin(request):
        return redirect('/login')

    today = timezone.localdate()

    context = {

        'total_users': UserRegistration.objects.count(),

        'total_transactions': Transaction.objects.count(),

        'total_income': Transaction.objects.filter(
            transaction_type='income'
        ).aggregate(
            total=Sum('amount')
        )['total'] or Decimal('0.00'),

        'total_expense': Transaction.objects.filter(
            transaction_type='expense'
        ).aggregate(
            total=Sum('amount')
        )['total'] or Decimal('0.00'),

        'total_categories': Category.objects.count(),

        'total_budgets': Budget.objects.count(),

        'total_savings_goals': SavingsGoal.objects.count(),

        'today_transactions': Transaction.objects.filter(
            transaction_date=today
        ).count(),

        'recent_transactions': Transaction.objects.select_related(
            'user',
            'category'
        ).order_by('-created_at')[:10],

        'recent_users': UserRegistration.objects.order_by(
            '-created_at'
        )[:5]

    }

    return render(
        request,
        'ADMIN/home.html',
        context
    )


# ==========================================
# 6. USER DASHBOARD
# ==========================================

def user_home(request):

    if not check_user(request):
        return redirect('/login')

    user = get_user_profile(request)

    today = timezone.localdate()

    month_start = today.replace(day=1)

    totals = get_transaction_totals(user)

    monthly_totals = get_transaction_totals(
        user,
        month_start,
        today
    )

    context = {

        'user': user,

        'total_income': totals['total_income'],

        'total_expense': totals['total_expense'],

        'balance': totals['balance'],

        'monthly_income': monthly_totals['total_income'],

        'monthly_expense': monthly_totals['total_expense'],

        'monthly_balance': monthly_totals['balance'],

        'total_transactions': Transaction.objects.filter(
            user=user
        ).count(),

        'total_budgets': Budget.objects.filter(
            user=user,
            status='active'
        ).count(),

        'total_savings_goals': SavingsGoal.objects.filter(
            user=user,
            status='active'
        ).count(),

        'recent_transactions': Transaction.objects.filter(
            user=user
        ).select_related(
            'category'
        ).order_by('-transaction_date', '-created_at')[:5],

        'categories': Category.objects.filter(
            is_active=True
        ),

        'unread_notifications': Notification.objects.filter(
            user=user,
            is_read=False
        ).count()

    }

    return render(
        request,
        'USER/home.html',
        context
    )


# ==========================================
# 7. USER PROFILE
# ==========================================

def user_profile(request):

    if not check_user(request):
        return redirect('/login')

    user = get_user_profile(request)

    if request.method == 'POST':

        name = request.POST.get('name')
        email = request.POST.get('email')
        phone = request.POST.get('phone')

        if not all([name, email, phone]):

            messages.error(request, 'Please fill all required fields.')

            return redirect('/user_profile')

        try:
            validate_email(email)
        except ValidationError:

            messages.error(request, 'Invalid email address.')

            return redirect('/user_profile')

        if UserRegistration.objects.filter(
            email=email
        ).exclude(id=user.id).exists():

            messages.error(request, 'Email already exists.')

            return redirect('/user_profile')

        if Login.objects.filter(
            email=email
        ).exclude(id=user.login.id).exists():

            messages.error(request, 'Email already exists.')

            return redirect('/user_profile')

        user.name = name
        user.email = email
        user.phone = phone
        user.address = request.POST.get('address')

        if request.FILES.get('profile_image'):

            user.profile_image = request.FILES.get('profile_image')

        user.save()

        user.login.email = email

        user.login.save(update_fields=['email'])

        messages.success(request, 'Profile updated successfully.')

        return redirect('/user_profile')

    return render(
        request,
        'USER/profile.html',
        {'user': user}
    )


# ==========================================
# 8. VIEW CATEGORIES - ADMIN
# ==========================================

def view_categories(request):

    if not check_admin(request):
        return redirect('/login')

    categories = Category.objects.annotate(
        total_transactions=Count('transactions')
    ).order_by('category_type', 'name')

    return render(
        request,
        'ADMIN/view_categories.html',
        {'categories': categories}
    )


# ==========================================
# 9. ADD CATEGORY - ADMIN
# ==========================================

def add_category(request):

    if not check_admin(request):
        return redirect('/login')

    if request.method == 'POST':

        name = request.POST.get('name')
        category_type = request.POST.get('category_type')

        if not name:

            messages.error(request, 'Category name is required.')

            return redirect('/add_category')

        if category_type not in ['income', 'expense']:

            messages.error(request, 'Invalid category type.')

            return redirect('/add_category')

        if Category.objects.filter(
            name__iexact=name,
            category_type=category_type
        ).exists():

            messages.error(request, 'Category already exists.')

            return redirect('/add_category')

        Category.objects.create(
            name=name,
            category_type=category_type,
            description=request.POST.get('description'),
            icon=request.POST.get('icon'),
            color=request.POST.get('color')
        )

        messages.success(request, 'Category added successfully.')

        return redirect('/view_categories')

    return render(
        request,
        'ADMIN/add_category.html'
    )


# ==========================================
# 10. UPDATE CATEGORY - ADMIN
# ==========================================

def update_category(request, category_id):

    if not check_admin(request):
        return redirect('/login')

    category = get_object_or_404(
        Category,
        id=category_id
    )

    if request.method == 'POST':

        name = request.POST.get('name')
        category_type = request.POST.get('category_type')

        if not name or category_type not in ['income', 'expense']:

            messages.error(request, 'Invalid category details.')

            return redirect(f'/update_category/{category.id}')

        if Category.objects.filter(
            name__iexact=name,
            category_type=category_type
        ).exclude(id=category.id).exists():

            messages.error(request, 'Category already exists.')

            return redirect(f'/update_category/{category.id}')

        category.name = name
        category.category_type = category_type
        category.description = request.POST.get('description')
        category.icon = request.POST.get('icon')
        category.color = request.POST.get('color')
        category.is_active = request.POST.get('is_active') == 'on'

        category.save()

        messages.success(request, 'Category updated successfully.')

        return redirect('/view_categories')

    return render(
        request,
        'ADMIN/update_category.html',
        {'category': category}
    )


# ==========================================
# 11. DELETE CATEGORY - ADMIN
# ==========================================

def delete_category(request, category_id):

    if not check_admin(request):
        return redirect('/login')

    category = get_object_or_404(
        Category,
        id=category_id
    )

    if request.method == 'POST':

        if Transaction.objects.filter(category=category).exists():

            messages.error(
                request,
                'Cannot delete a category with existing transactions. '
                'Deactivate it instead.'
            )

        else:

            category.delete()

            messages.success(request, 'Category deleted successfully.')

    return redirect('/view_categories')


# ==========================================
# 12. VIEW TRANSACTIONS - USER
# ==========================================

def user_view_transactions(request):

    if not check_user(request):
        return redirect('/login')

    user = get_user_profile(request)

    transactions = Transaction.objects.filter(
        user=user
    ).select_related(
        'category'
    ).order_by('-transaction_date', '-created_at')

    transaction_type = request.GET.get('type')
    category_id = request.GET.get('category')
    search = request.GET.get('search')

    if transaction_type in ['income', 'expense']:

        transactions = transactions.filter(
            transaction_type=transaction_type
        )

    if category_id:

        transactions = transactions.filter(
            category_id=category_id
        )

    if search:

        transactions = transactions.filter(
            Q(title__icontains=search) |
            Q(description__icontains=search) |
            Q(category__name__icontains=search)
        )

    context = {

        'transactions': transactions,

        'categories': Category.objects.filter(
            is_active=True
        ),

        'selected_type': transaction_type,

        'selected_category': category_id,

        'search': search

    }

    return render(
        request,
        'USER/view_transactions.html',
        context
    )


# ==========================================
# 13. ADD TRANSACTION - USER
# ==========================================

def add_transaction(request):

    if not check_user(request):
        return redirect('/login')

    user = get_user_profile(request)

    categories = Category.objects.filter(
        is_active=True
    )

    if request.method == 'POST':

        title = request.POST.get('title')
        transaction_type = request.POST.get('transaction_type')
        category_id = request.POST.get('category')

        try:

            amount = validate_amount(
                request.POST.get('amount')
            )

        except ValueError as e:

            messages.error(request, str(e))

            return redirect('/add_transaction')

        if not title or transaction_type not in ['income', 'expense']:

            messages.error(request, 'Invalid transaction details.')

            return redirect('/add_transaction')

        category = None

        if category_id:

            category = get_object_or_404(
                Category,
                id=category_id,
                is_active=True,
                category_type=transaction_type
            )

        transaction_date = request.POST.get('transaction_date')

        try:

            transaction_date = date.fromisoformat(transaction_date)

        except (ValueError, TypeError):

            messages.error(request, 'Invalid transaction date.')

            return redirect('/add_transaction')

        Transaction.objects.create(
            user=user,
            category=category,
            transaction_type=transaction_type,
            title=title,
            amount=amount,
            payment_method=request.POST.get('payment_method'),
            transaction_date=transaction_date,
            description=request.POST.get('description'),
            receipt=request.FILES.get('receipt')
        )

        messages.success(request, 'Transaction added successfully.')

        return redirect('/user_view_transactions')

    return render(
        request,
        'USER/add_transaction.html',
        {'categories': categories}
    )


# ==========================================
# 14. UPDATE TRANSACTION - USER
# ==========================================

def update_transaction(request, transaction_id):

    if not check_user(request):
        return redirect('/login')

    user = get_user_profile(request)

    transaction_obj = get_object_or_404(
        Transaction,
        id=transaction_id,
        user=user
    )

    categories = Category.objects.filter(
        is_active=True
    )

    if request.method == 'POST':

        title = request.POST.get('title')
        transaction_type = request.POST.get('transaction_type')

        if not title or transaction_type not in ['income', 'expense']:

            messages.error(request, 'Invalid transaction details.')

            return redirect(f'/update_transaction/{transaction_obj.id}')

        try:

            amount = validate_amount(
                request.POST.get('amount')
            )

            transaction_date = date.fromisoformat(
                request.POST.get('transaction_date')
            )

        except (ValueError, TypeError):

            messages.error(request, 'Invalid amount or transaction date.')

            return redirect(f'/update_transaction/{transaction_obj.id}')

        category_id = request.POST.get('category')

        category = None

        if category_id:

            category = get_object_or_404(
                Category,
                id=category_id,
                is_active=True,
                category_type=transaction_type
            )

        transaction_obj.title = title
        transaction_obj.transaction_type = transaction_type
        transaction_obj.category = category
        transaction_obj.amount = amount
        transaction_obj.payment_method = request.POST.get('payment_method')
        transaction_obj.transaction_date = transaction_date
        transaction_obj.description = request.POST.get('description')

        if request.FILES.get('receipt'):

            transaction_obj.receipt = request.FILES.get('receipt')

        transaction_obj.save()

        messages.success(request, 'Transaction updated successfully.')

        return redirect('/user_view_transactions')

    return render(
        request,
        'USER/update_transaction.html',
        {
            'transaction': transaction_obj,
            'categories': categories
        }
    )


# ==========================================
# 15. DELETE TRANSACTION - USER
# ==========================================

def delete_transaction(request, transaction_id):

    if not check_user(request):
        return redirect('/login')

    user = get_user_profile(request)

    transaction_obj = get_object_or_404(
        Transaction,
        id=transaction_id,
        user=user
    )

    if request.method == 'POST':

        transaction_obj.delete()

        messages.success(request, 'Transaction deleted successfully.')

    return redirect('/user_view_transactions')


# ==========================================
# 16. TRANSACTION DETAILS - USER
# ==========================================

def transaction_details(request, transaction_id):

    if not check_user(request):
        return redirect('/login')

    user = get_user_profile(request)

    transaction_obj = get_object_or_404(
        Transaction.objects.select_related('category'),
        id=transaction_id,
        user=user
    )

    return render(
        request,
        'USER/transaction_details.html',
        {'transaction': transaction_obj}
    )


# ==========================================
# 17. VIEW BUDGETS - USER
# ==========================================

def user_view_budgets(request):

    if not check_user(request):
        return redirect('/login')

    user = get_user_profile(request)

    budgets = Budget.objects.filter(
        user=user
    ).select_related(
        'category'
    ).order_by('-created_at')

    budget_data = []

    for budget in budgets:

        spent = get_budget_spent(budget)

        remaining = budget.budget_amount - spent

        percentage = (
            (spent / budget.budget_amount) * 100
        ) if budget.budget_amount > 0 else 0

        budget_data.append({

            'budget': budget,

            'spent': spent,

            'remaining': remaining,

            'percentage': round(percentage, 2)

        })

    return render(
        request,
        'USER/view_budgets.html',
        {'budget_data': budget_data}
    )


# ==========================================
# 18. ADD BUDGET - USER
# ==========================================

def add_budget(request):

    if not check_user(request):
        return redirect('/login')

    user = get_user_profile(request)

    categories = Category.objects.filter(
        category_type='expense',
        is_active=True
    )

    if request.method == 'POST':

        budget_name = request.POST.get('budget_name')

        category = get_object_or_404(
            Category,
            id=request.POST.get('category'),
            category_type='expense',
            is_active=True
        )

        try:

            budget_amount = validate_amount(
                request.POST.get('budget_amount')
            )

            start_date = date.fromisoformat(
                request.POST.get('start_date')
            )

            end_date = date.fromisoformat(
                request.POST.get('end_date')
            )

            if start_date > end_date:
                raise ValueError

        except (ValueError, TypeError):

            messages.error(request, 'Invalid budget amount or date range.')

            return redirect('/add_budget')

        Budget.objects.create(
            user=user,
            category=category,
            budget_name=budget_name,
            budget_amount=budget_amount,
            start_date=start_date,
            end_date=end_date
        )

        messages.success(request, 'Budget created successfully.')

        return redirect('/user_view_budgets')

    return render(
        request,
        'USER/add_budget.html',
        {'categories': categories}
    )


# ==========================================
# 19. UPDATE BUDGET - USER
# ==========================================

def update_budget(request, budget_id):

    if not check_user(request):
        return redirect('/login')

    user = get_user_profile(request)

    budget = get_object_or_404(
        Budget,
        id=budget_id,
        user=user
    )

    categories = Category.objects.filter(
        category_type='expense',
        is_active=True
    )

    if request.method == 'POST':

        try:

            budget_amount = validate_amount(
                request.POST.get('budget_amount')
            )

            start_date = date.fromisoformat(
                request.POST.get('start_date')
            )

            end_date = date.fromisoformat(
                request.POST.get('end_date')
            )

            if start_date > end_date:
                raise ValueError

        except (ValueError, TypeError):

            messages.error(request, 'Invalid budget details.')

            return redirect(f'/update_budget/{budget.id}')

        budget.category = get_object_or_404(
            Category,
            id=request.POST.get('category'),
            category_type='expense',
            is_active=True
        )

        budget.budget_name = request.POST.get('budget_name')
        budget.budget_amount = budget_amount
        budget.start_date = start_date
        budget.end_date = end_date
        budget.status = request.POST.get('status')

        budget.save()

        messages.success(request, 'Budget updated successfully.')

        return redirect('/user_view_budgets')

    return render(
        request,
        'USER/update_budget.html',
        {
            'budget': budget,
            'categories': categories
        }
    )


# ==========================================
# 20. DELETE BUDGET - USER
# ==========================================

def delete_budget(request, budget_id):

    if not check_user(request):
        return redirect('/login')

    user = get_user_profile(request)

    budget = get_object_or_404(
        Budget,
        id=budget_id,
        user=user
    )

    if request.method == 'POST':

        budget.delete()

        messages.success(request, 'Budget deleted successfully.')

    return redirect('/user_view_budgets')


# ==========================================
# 21. BUDGET DETAILS - USER
# ==========================================

def budget_details(request, budget_id):

    if not check_user(request):
        return redirect('/login')

    user = get_user_profile(request)

    budget = get_object_or_404(
        Budget.objects.select_related('category'),
        id=budget_id,
        user=user
    )

    spent = get_budget_spent(budget)

    remaining = budget.budget_amount - spent

    percentage = (
        (spent / budget.budget_amount) * 100
    ) if budget.budget_amount > 0 else 0

    context = {

        'budget': budget,

        'spent': spent,

        'remaining': remaining,

        'percentage': round(percentage, 2),

        'transactions': Transaction.objects.filter(
            user=user,
            category=budget.category,
            transaction_type='expense',
            transaction_date__range=[
                budget.start_date,
                budget.end_date
            ]
        ).order_by('-transaction_date')

    }

    return render(
        request,
        'USER/budget_details.html',
        context
    )


# ==========================================
# 22. VIEW SAVINGS GOALS - USER
# ==========================================

def user_view_savings_goals(request):

    if not check_user(request):
        return redirect('/login')

    user = get_user_profile(request)

    savings_goals = SavingsGoal.objects.filter(
        user=user
    ).order_by('-created_at')

    goal_data = []

    for goal in savings_goals:

        remaining = goal.target_amount - goal.current_amount

        percentage = (
            (goal.current_amount / goal.target_amount) * 100
        ) if goal.target_amount > 0 else 0

        goal_data.append({

            'goal': goal,

            'remaining': remaining,

            'percentage': round(percentage, 2)

        })

    return render(
        request,
        'USER/view_savings_goals.html',
        {'goal_data': goal_data}
    )


# ==========================================
# 23. ADD SAVINGS GOAL - USER
# ==========================================

def add_savings_goal(request):

    if not check_user(request):
        return redirect('/login')

    user = get_user_profile(request)

    if request.method == 'POST':

        goal_name = request.POST.get('goal_name')

        try:

            target_amount = validate_amount(
                request.POST.get('target_amount')
            )

            current_amount = Decimal(
                request.POST.get('current_amount') or '0'
            )

            if current_amount < 0:
                raise ValueError

            target_date = request.POST.get('target_date') or None

            if target_date:
                target_date = date.fromisoformat(target_date)

        except (ValueError, TypeError, InvalidOperation):

            messages.error(request, 'Invalid savings goal details.')

            return redirect('/add_savings_goal')

        if not goal_name:

            messages.error(request, 'Goal name is required.')

            return redirect('/add_savings_goal')

        status = 'completed' if current_amount >= target_amount else 'active'

        SavingsGoal.objects.create(
            user=user,
            goal_name=goal_name,
            target_amount=target_amount,
            current_amount=current_amount,
            target_date=target_date,
            description=request.POST.get('description'),
            status=status
        )

        messages.success(request, 'Savings goal created successfully.')

        return redirect('/user_view_savings_goals')

    return render(
        request,
        'USER/add_savings_goal.html'
    )


# ==========================================
# 24. UPDATE SAVINGS GOAL - USER
# ==========================================

def update_savings_goal(request, goal_id):

    if not check_user(request):
        return redirect('/login')

    user = get_user_profile(request)

    goal = get_object_or_404(
        SavingsGoal,
        id=goal_id,
        user=user
    )

    if request.method == 'POST':

        try:

            target_amount = validate_amount(
                request.POST.get('target_amount')
            )

            current_amount = Decimal(
                request.POST.get('current_amount') or '0'
            )

            if current_amount < 0:
                raise ValueError

            target_date = request.POST.get('target_date') or None

            if target_date:
                target_date = date.fromisoformat(target_date)

        except (ValueError, TypeError, InvalidOperation):

            messages.error(request, 'Invalid savings goal details.')

            return redirect(f'/update_savings_goal/{goal.id}')

        goal.goal_name = request.POST.get('goal_name')
        goal.target_amount = target_amount
        goal.current_amount = current_amount
        goal.target_date = target_date
        goal.description = request.POST.get('description')

        if current_amount >= target_amount:
            goal.status = 'completed'
        else:
            goal.status = request.POST.get('status', 'active')

        goal.save()

        messages.success(request, 'Savings goal updated successfully.')

        return redirect('/user_view_savings_goals')

    return render(
        request,
        'USER/update_savings_goal.html',
        {'goal': goal}
    )


# ==========================================
# 25. DELETE SAVINGS GOAL - USER
# ==========================================

def delete_savings_goal(request, goal_id):

    if not check_user(request):
        return redirect('/login')

    user = get_user_profile(request)

    goal = get_object_or_404(
        SavingsGoal,
        id=goal_id,
        user=user
    )

    if request.method == 'POST':

        goal.delete()

        messages.success(request, 'Savings goal deleted successfully.')

    return redirect('/user_view_savings_goals')


# ==========================================
# 26. ADD SAVINGS TO GOAL - USER
# ==========================================

def add_savings_to_goal(request, goal_id):

    if not check_user(request):
        return redirect('/login')

    user = get_user_profile(request)

    goal = get_object_or_404(
        SavingsGoal,
        id=goal_id,
        user=user
    )

    if request.method == 'POST':

        try:

            amount = validate_amount(
                request.POST.get('amount')
            )

        except ValueError as e:

            messages.error(request, str(e))

            return redirect(f'/add_savings_to_goal/{goal.id}')

        if goal.status != 'active':

            messages.error(request, 'This savings goal is not active.')

            return redirect('/user_view_savings_goals')

        goal.current_amount += amount

        if goal.current_amount >= goal.target_amount:

            goal.status = 'completed'

        goal.save()

        messages.success(request, 'Savings amount updated successfully.')

        return redirect('/user_view_savings_goals')

    return render(
        request,
        'USER/add_savings_to_goal.html',
        {'goal': goal}
    )


# ==========================================
# 27. VIEW RECURRING TRANSACTIONS - USER
# ==========================================

def user_view_recurring_transactions(request):

    if not check_user(request):
        return redirect('/login')

    user = get_user_profile(request)

    recurring_transactions = RecurringTransaction.objects.filter(
        user=user
    ).select_related(
        'category'
    ).order_by('-created_at')

    return render(
        request,
        'USER/view_recurring_transactions.html',
        {'recurring_transactions': recurring_transactions}
    )


# ==========================================
# 28. ADD RECURRING TRANSACTION - USER
# ==========================================

def add_recurring_transaction(request):

    if not check_user(request):
        return redirect('/login')

    user = get_user_profile(request)

    if request.method == 'POST':

        title = request.POST.get('title')
        transaction_type = request.POST.get('transaction_type')
        frequency = request.POST.get('frequency')

        if not title or transaction_type not in ['income', 'expense']:

            messages.error(request, 'Invalid recurring transaction details.')

            return redirect('/add_recurring_transaction')

        if frequency not in ['daily', 'weekly', 'monthly', 'yearly']:

            messages.error(request, 'Invalid recurring frequency.')

            return redirect('/add_recurring_transaction')

        try:

            amount = validate_amount(
                request.POST.get('amount')
            )

            start_date = date.fromisoformat(
                request.POST.get('start_date')
            )

            end_date = request.POST.get('end_date') or None

            if end_date:
                end_date = date.fromisoformat(end_date)

                if end_date < start_date:
                    raise ValueError

        except (ValueError, TypeError):

            messages.error(request, 'Invalid amount or date range.')

            return redirect('/add_recurring_transaction')

        category = None

        category_id = request.POST.get('category')

        if category_id:

            category = get_object_or_404(
                Category,
                id=category_id,
                category_type=transaction_type,
                is_active=True
            )

        RecurringTransaction.objects.create(
            user=user,
            category=category,
            title=title,
            amount=amount,
            transaction_type=transaction_type,
            frequency=frequency,
            start_date=start_date,
            end_date=end_date
        )

        messages.success(
            request,
            'Recurring transaction created successfully.'
        )

        return redirect('/user_view_recurring_transactions')

    return render(
        request,
        'USER/add_recurring_transaction.html',
        {
            'categories': Category.objects.filter(is_active=True)
        }
    )


# ==========================================
# 29. UPDATE RECURRING TRANSACTION - USER
# ==========================================

def update_recurring_transaction(request, recurring_id):

    if not check_user(request):
        return redirect('/login')

    user = get_user_profile(request)

    recurring = get_object_or_404(
        RecurringTransaction,
        id=recurring_id,
        user=user
    )

    if request.method == 'POST':

        try:

            amount = validate_amount(
                request.POST.get('amount')
            )

            start_date = date.fromisoformat(
                request.POST.get('start_date')
            )

            end_date = request.POST.get('end_date') or None

            if end_date:
                end_date = date.fromisoformat(end_date)

                if end_date < start_date:
                    raise ValueError

        except (ValueError, TypeError):

            messages.error(request, 'Invalid recurring transaction details.')

            return redirect(f'/update_recurring_transaction/{recurring.id}')

        transaction_type = request.POST.get('transaction_type')

        frequency = request.POST.get('frequency')

        if transaction_type not in ['income', 'expense']:

            messages.error(request, 'Invalid transaction type.')

            return redirect(f'/update_recurring_transaction/{recurring.id}')

        if frequency not in ['daily', 'weekly', 'monthly', 'yearly']:

            messages.error(request, 'Invalid frequency.')

            return redirect(f'/update_recurring_transaction/{recurring.id}')

        category = None

        category_id = request.POST.get('category')

        if category_id:

            category = get_object_or_404(
                Category,
                id=category_id,
                category_type=transaction_type,
                is_active=True
            )

        recurring.title = request.POST.get('title')
        recurring.amount = amount
        recurring.transaction_type = transaction_type
        recurring.frequency = frequency
        recurring.category = category
        recurring.start_date = start_date
        recurring.end_date = end_date
        recurring.is_active = request.POST.get('is_active') == 'on'

        recurring.save()

        messages.success(
            request,
            'Recurring transaction updated successfully.'
        )

        return redirect('/user_view_recurring_transactions')

    return render(
        request,
        'USER/update_recurring_transaction.html',
        {
            'recurring': recurring,
            'categories': Category.objects.filter(is_active=True)
        }
    )


# ==========================================
# 30. DELETE RECURRING TRANSACTION - USER
# ==========================================

def delete_recurring_transaction(request, recurring_id):

    if not check_user(request):
        return redirect('/login')

    user = get_user_profile(request)

    recurring = get_object_or_404(
        RecurringTransaction,
        id=recurring_id,
        user=user
    )

    if request.method == 'POST':

        recurring.delete()

        messages.success(
            request,
            'Recurring transaction deleted successfully.'
        )

    return redirect('/user_view_recurring_transactions')


# ==========================================
# 31. VIEW FINANCIAL REPORT - USER
# ==========================================

def user_financial_report(request):

    if not check_user(request):
        return redirect('/login')

    user = get_user_profile(request)

    start_date, end_date = get_date_range(request)

    if start_date is None:

        messages.error(request, 'Invalid report date range.')

        return redirect('/user_financial_report')

    transactions = Transaction.objects.filter(
        user=user,
        transaction_date__range=[start_date, end_date]
    ).select_related(
        'category'
    )

    totals = get_transaction_totals(
        user,
        start_date,
        end_date
    )

    category_expenses = transactions.filter(
        transaction_type='expense'
    ).values(
        'category__name'
    ).annotate(
        total=Sum('amount')
    ).order_by('-total')

    category_income = transactions.filter(
        transaction_type='income'
    ).values(
        'category__name'
    ).annotate(
        total=Sum('amount')
    ).order_by('-total')

    context = {

        'start_date': start_date,

        'end_date': end_date,

        'total_income': totals['total_income'],

        'total_expense': totals['total_expense'],

        'total_savings': totals['balance'],

        'category_expenses': category_expenses,

        'category_income': category_income,

        'transactions': transactions.order_by('-transaction_date')

    }

    return render(
        request,
        'USER/financial_report.html',
        context
    )


# ==========================================
# 32. GENERATE FINANCIAL REPORT - USER
# ==========================================

def generate_financial_report(request):

    if not check_user(request):
        return redirect('/login')

    user = get_user_profile(request)

    if request.method == 'POST':

        report_type = request.POST.get('report_type')

        if report_type not in [
            'daily',
            'weekly',
            'monthly',
            'yearly',
            'custom'
        ]:

            messages.error(request, 'Invalid report type.')

            return redirect('/generate_financial_report')

        today = timezone.localdate()

        try:

            if report_type == 'daily':

                start_date = today
                end_date = today

            elif report_type == 'weekly':

                start_date = today - timedelta(days=6)
                end_date = today

            elif report_type == 'monthly':

                start_date = today.replace(day=1)
                end_date = today

            elif report_type == 'yearly':

                start_date = today.replace(month=1, day=1)
                end_date = today

            else:

                start_date = date.fromisoformat(
                    request.POST.get('start_date')
                )

                end_date = date.fromisoformat(
                    request.POST.get('end_date')
                )

                if start_date > end_date:
                    raise ValueError

        except (ValueError, TypeError):

            messages.error(request, 'Invalid report date range.')

            return redirect('/generate_financial_report')

        totals = get_transaction_totals(
            user,
            start_date,
            end_date
        )

        title = f"{report_type.title()} Financial Report"

        FinancialReport.objects.create(
            user=user,
            report_type=report_type,
            title=title,
            start_date=start_date,
            end_date=end_date,
            total_income=totals['total_income'],
            total_expense=totals['total_expense'],
            total_savings=totals['balance']
        )

        messages.success(request, 'Financial report generated successfully.')

        return redirect('/user_view_reports')

    return render(
        request,
        'USER/generate_financial_report.html'
    )


# ==========================================
# 33. VIEW SAVED REPORTS - USER
# ==========================================

def user_view_reports(request):

    if not check_user(request):
        return redirect('/login')

    user = get_user_profile(request)

    reports = FinancialReport.objects.filter(
        user=user
    ).order_by('-generated_at')

    return render(
        request,
        'USER/view_reports.html',
        {'reports': reports}
    )


# ==========================================
# 34. REPORT DETAILS - USER
# ==========================================

def report_details(request, report_id):

    if not check_user(request):
        return redirect('/login')

    user = get_user_profile(request)

    report = get_object_or_404(
        FinancialReport,
        id=report_id,
        user=user
    )

    transactions = Transaction.objects.filter(
        user=user,
        transaction_date__range=[
            report.start_date,
            report.end_date
        ]
    ).select_related(
        'category'
    ).order_by('-transaction_date')

    context = {

        'report': report,

        'transactions': transactions

    }

    return render(
        request,
        'USER/report_details.html',
        context
    )


# ==========================================
# 35. DELETE REPORT - USER
# ==========================================

def delete_report(request, report_id):

    if not check_user(request):
        return redirect('/login')

    user = get_user_profile(request)

    report = get_object_or_404(
        FinancialReport,
        id=report_id,
        user=user
    )

    if request.method == 'POST':

        report.delete()

        messages.success(request, 'Report deleted successfully.')

    return redirect('/user_view_reports')


# ==========================================
# 36. EXPORT TRANSACTIONS - USER
# ==========================================

def export_transactions(request):

    if not check_user(request):
        return redirect('/login')

    user = get_user_profile(request)

    transactions = Transaction.objects.filter(
        user=user
    ).select_related(
        'category'
    ).order_by('-transaction_date')

    response = HttpResponse(
        content_type='text/csv'
    )

    response['Content-Disposition'] = (
        'attachment; filename="expense_tracker_transactions.csv"'
    )

    writer = csv.writer(response)

    writer.writerow([
        'Title',
        'Transaction Type',
        'Category',
        'Amount',
        'Payment Method',
        'Transaction Date',
        'Description'
    ])

    for item in transactions:

        writer.writerow([

            item.title,

            item.transaction_type,

            item.category.name if item.category else 'Uncategorized',

            item.amount,

            item.payment_method,

            item.transaction_date,

            item.description

        ])

    return response


# ==========================================
# 37. VIEW NOTIFICATIONS - USER
# ==========================================

def user_notifications(request):

    if not check_user(request):
        return redirect('/login')

    user = get_user_profile(request)

    notifications = Notification.objects.filter(
        user=user
    ).order_by('-created_at')

    return render(
        request,
        'USER/notifications.html',
        {'notifications': notifications}
    )


# ==========================================
# 38. MARK NOTIFICATION AS READ - USER
# ==========================================

def mark_notification_read(request, notification_id):

    if not check_user(request):
        return redirect('/login')

    user = get_user_profile(request)

    notification = get_object_or_404(
        Notification,
        id=notification_id,
        user=user
    )

    if request.method == 'POST':

        notification.is_read = True

        notification.save(update_fields=['is_read'])

        messages.success(
            request,
            'Notification marked as read.'
        )

    return redirect('/user_notifications')


# ==========================================
# 39. MARK ALL NOTIFICATIONS AS READ - USER
# ==========================================

def mark_all_notifications_read(request):

    if not check_user(request):
        return redirect('/login')

    user = get_user_profile(request)

    if request.method == 'POST':

        Notification.objects.filter(
            user=user,
            is_read=False
        ).update(is_read=True)

        messages.success(
            request,
            'All notifications marked as read.'
        )

    return redirect('/user_notifications')


# ==========================================
# 40. VIEW ALL USERS - ADMIN
# ==========================================

def view_users(request):

    if not check_admin(request):
        return redirect('/login')

    users = UserRegistration.objects.select_related(
        'login'
    ).annotate(
        total_transactions=Count('transactions')
    ).order_by('-created_at')

    search = request.GET.get('search')

    if search:

        users = users.filter(
            Q(name__icontains=search) |
            Q(email__icontains=search) |
            Q(phone__icontains=search) |
            Q(login__username__icontains=search)
        )

    return render(
        request,
        'ADMIN/view_users.html',
        {
            'users': users,
            'search': search
        }
    )


# ==========================================
# 41. USER DETAILS - ADMIN
# ==========================================

def user_details(request, user_id):

    if not check_admin(request):
        return redirect('/login')

    user = get_object_or_404(
        UserRegistration,
        id=user_id
    )

    transactions = Transaction.objects.filter(
        user=user
    ).select_related(
        'category'
    ).order_by('-transaction_date')

    totals = get_transaction_totals(user)

    context = {

        'user': user,

        'transactions': transactions[:10],

        'total_transactions': transactions.count(),

        'total_income': totals['total_income'],

        'total_expense': totals['total_expense'],

        'balance': totals['balance'],

        'total_budgets': Budget.objects.filter(
            user=user
        ).count(),

        'total_savings_goals': SavingsGoal.objects.filter(
            user=user
        ).count()

    }

    return render(
        request,
        'ADMIN/user_details.html',
        context
    )


# ==========================================
# 42. VIEW ALL TRANSACTIONS - ADMIN
# ==========================================

def admin_view_transactions(request):

    if not check_admin(request):
        return redirect('/login')

    transactions = Transaction.objects.select_related(
        'user',
        'category'
    ).order_by('-created_at')

    transaction_type = request.GET.get('type')
    search = request.GET.get('search')

    if transaction_type in ['income', 'expense']:

        transactions = transactions.filter(
            transaction_type=transaction_type
        )

    if search:

        transactions = transactions.filter(
            Q(title__icontains=search) |
            Q(user__name__icontains=search) |
            Q(user__email__icontains=search)
        )

    context = {

        'transactions': transactions,

        'selected_type': transaction_type,

        'search': search

    }

    return render(
        request,
        'ADMIN/view_transactions.html',
        context
    )


# ==========================================
# 43. ADMIN ANALYTICS DASHBOARD
# ==========================================

def admin_analytics(request):

    if not check_admin(request):
        return redirect('/login')

    today = timezone.localdate()

    month_start = today.replace(day=1)

    context = {

        'total_users': UserRegistration.objects.count(),

        'total_transactions': Transaction.objects.count(),

        'total_income': Transaction.objects.filter(
            transaction_type='income'
        ).aggregate(
            total=Sum('amount')
        )['total'] or Decimal('0.00'),

        'total_expense': Transaction.objects.filter(
            transaction_type='expense'
        ).aggregate(
            total=Sum('amount')
        )['total'] or Decimal('0.00'),

        'monthly_income': Transaction.objects.filter(
            transaction_type='income',
            transaction_date__gte=month_start,
            transaction_date__lte=today
        ).aggregate(
            total=Sum('amount')
        )['total'] or Decimal('0.00'),

        'monthly_expense': Transaction.objects.filter(
            transaction_type='expense',
            transaction_date__gte=month_start,
            transaction_date__lte=today
        ).aggregate(
            total=Sum('amount')
        )['total'] or Decimal('0.00'),

        'today_transactions': Transaction.objects.filter(
            transaction_date=today
        ).count(),

        'top_expense_categories': Category.objects.filter(
            category_type='expense'
        ).annotate(
            total_amount=Sum(
                'transactions__amount',
                filter=Q(
                    transactions__transaction_type='expense'
                )
            )
        ).order_by('-total_amount')[:10],

        'top_income_categories': Category.objects.filter(
            category_type='income'
        ).annotate(
            total_amount=Sum(
                'transactions__amount',
                filter=Q(
                    transactions__transaction_type='income'
                )
            )
        ).order_by('-total_amount')[:10]

    }

    return render(
        request,
        'ADMIN/analytics.html',
        context
    )


# ==========================================
# 44. DAILY FINANCIAL ANALYTICS - ADMIN
# ==========================================

def daily_analytics(request):

    if not check_admin(request):
        return redirect('/login')

    selected_date = request.GET.get('date')

    try:

        report_date = (
            date.fromisoformat(selected_date)
            if selected_date
            else timezone.localdate()
        )

    except ValueError:

        messages.error(request, 'Invalid date.')

        return redirect('/daily_analytics')

    transactions = Transaction.objects.filter(
        transaction_date=report_date
    )

    context = {

        'report_date': report_date,

        'total_transactions': transactions.count(),

        'total_income': transactions.filter(
            transaction_type='income'
        ).aggregate(
            total=Sum('amount')
        )['total'] or Decimal('0.00'),

        'total_expense': transactions.filter(
            transaction_type='expense'
        ).aggregate(
            total=Sum('amount')
        )['total'] or Decimal('0.00'),

        'transactions': transactions.select_related(
            'user',
            'category'
        )

    }

    return render(
        request,
        'ADMIN/daily_analytics.html',
        context
    )


# ==========================================
# 45. MONTHLY FINANCIAL ANALYTICS - ADMIN
# ==========================================

def monthly_analytics(request):

    if not check_admin(request):
        return redirect('/login')

    today = timezone.localdate()

    selected_month = request.GET.get('month')

    try:

        if selected_month:

            year, month = map(int, selected_month.split('-'))

            start_date = date(year, month, 1)

        else:

            start_date = today.replace(day=1)

    except (ValueError, TypeError):

        messages.error(request, 'Invalid month.')

        return redirect('/monthly_analytics')

    if start_date > today:

        messages.error(request, 'Future month is not available.')

        return redirect('/monthly_analytics')

    if start_date.month == 12:

        next_month = date(start_date.year + 1, 1, 1)

    else:

        next_month = date(
            start_date.year,
            start_date.month + 1,
            1
        )

    end_date = min(
        next_month - timedelta(days=1),
        today
    )

    transactions = Transaction.objects.filter(
        transaction_date__range=[start_date, end_date]
    )

    context = {

        'start_date': start_date,

        'end_date': end_date,

        'total_transactions': transactions.count(),

        'total_income': transactions.filter(
            transaction_type='income'
        ).aggregate(
            total=Sum('amount')
        )['total'] or Decimal('0.00'),

        'total_expense': transactions.filter(
            transaction_type='expense'
        ).aggregate(
            total=Sum('amount')
        )['total'] or Decimal('0.00'),

        'category_expenses': transactions.filter(
            transaction_type='expense'
        ).values(
            'category__name'
        ).annotate(
            total=Sum('amount')
        ).order_by('-total'),

        'transactions': transactions.select_related(
            'user',
            'category'
        )

    }

    return render(
        request,
        'ADMIN/monthly_analytics.html',
        context
    )


# ==========================================
# 46. DELETE USER - ADMIN
# ==========================================

def delete_user(request, user_id):

    if not check_admin(request):
        return redirect('/login')

    user = get_object_or_404(
        UserRegistration,
        id=user_id
    )

    if request.method == 'POST':

        login_user = user.login

        login_user.delete()

        messages.success(request, 'User deleted successfully.')

    return redirect('/view_users')
