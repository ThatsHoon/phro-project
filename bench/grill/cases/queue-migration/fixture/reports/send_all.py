from reports.build import build_report
from reports.mail import send


def main():
    for customer in Customer.objects.filter(wants_report=True):
        send(customer.email, build_report(customer))
