import html
import logging
import smtplib
from email.message import EmailMessage
from typing import Tuple

from app.config import Settings
from app.models import Booking, ContactSubmission, ProductEnquiry, ServiceItem, TimeSlot

logger = logging.getLogger(__name__)


def send_smtp_email(
    settings: Settings,
    to_email: str,
    subject: str,
    plain_body: str,
    html_body: str,
) -> bool:
    """Send an email via configured SMTP server. Returns True on success, False otherwise."""
    if not settings.smtp_enabled:
        logger.info("SMTP disabled; skipping email to %s | subject=%s", to_email, subject)
        return False

    if not settings.smtp_host or not settings.smtp_from_email:
        logger.warning("SMTP enabled but SMTP_HOST or SMTP_FROM_EMAIL is missing.")
        return False

    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = f"{settings.smtp_from_name} <{settings.smtp_from_email}>"
    msg["To"] = to_email
    msg.set_content(plain_body)
    msg.add_alternative(html_body, subtype="html")

    try:
        with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=15) as server:
            server.ehlo()
            if settings.smtp_use_tls:
                server.starttls()
                server.ehlo()
            if settings.smtp_username and settings.smtp_password:
                server.login(settings.smtp_username, settings.smtp_password)
            server.send_message(msg)
        return True
    except Exception as exc:
        logger.exception("Failed to send SMTP email to %s: %s", to_email, exc)
        return False


def send_booking_notifications(
    settings: Settings,
    booking: Booking,
    service: ServiceItem,
    slot: TimeSlot,
) -> Tuple[bool, bool]:
    """Notify both the customer and the proprietor (V. Naresh) after booking creation."""
    slot_date_str = slot.slot_date.strftime("%d %b %Y (%A)")
    slot_window = f"{slot.start_time} - {slot.end_time}"

    esc_name = html.escape(booking.customer_name)
    esc_ref = html.escape(booking.booking_reference)
    esc_service = html.escape(service.name)
    esc_mode = html.escape(booking.preferred_mode)
    esc_phone = html.escape(booking.customer_phone)
    esc_email = html.escape(booking.customer_email)
    esc_address = html.escape(booking.customer_address)
    esc_device = html.escape(booking.device_details or "Not specified")
    esc_issue = html.escape(booking.issue_description)

    customer_subject = f"Booking Confirmed [{booking.booking_reference}] - {settings.business_name}"
    customer_plain = (
        f"Dear {booking.customer_name},\n\n"
        f"Your service appointment with {settings.business_name} is confirmed.\n\n"
        f"Booking Reference: {booking.booking_reference}\n"
        f"Service: {service.name}\n"
        f"Date: {slot_date_str}\n"
        f"Time Slot: {slot_window}\n"
        f"Service Mode: {booking.preferred_mode}\n"
        f"Device Details: {booking.device_details or 'Not specified'}\n\n"
        f"Shop Address:\n{settings.business_address}\n"
        f"Support Phones: {settings.business_primary_phone}, {settings.business_secondary_phone}\n\n"
        f"Regards,\n{settings.business_proprietor}\n{settings.business_name}\n"
        f"{settings.business_tagline}\n"
    )
    customer_html = f"""
    <div style="font-family:Segoe UI,Arial,sans-serif;max-width:600px;margin:0 auto;border:1px solid #e2e8f0;border-radius:10px;overflow:hidden;">
      <div style="background:#081A34;color:#ffffff;padding:20px 24px;">
        <h2 style="margin:0;font-size:20px;">{html.escape(settings.business_name)}</h2>
        <p style="margin:4px 0 0;color:#FFC738;font-size:13px;">{html.escape(settings.business_tagline)}</p>
      </div>
      <div style="padding:24px;background:#ffffff;color:#1e293b;">
        <p style="margin-top:0;">Dear <strong>{esc_name}</strong>,</p>
        <p>Your service appointment has been confirmed. Please save your booking reference below:</p>
        <div style="background:#F6F9FC;border-left:4px solid #0875C9;padding:14px 16px;margin:16px 0;border-radius:6px;">
          <p style="margin:0 0 6px;"><strong>Booking Reference:</strong> <span style="color:#0875C9;font-size:16px;">{esc_ref}</span></p>
          <p style="margin:0 0 6px;"><strong>Service:</strong> {esc_service}</p>
          <p style="margin:0 0 6px;"><strong>Date &amp; Time:</strong> {html.escape(slot_date_str)} | {html.escape(slot_window)}</p>
          <p style="margin:0 0 6px;"><strong>Service Mode:</strong> {esc_mode}</p>
          <p style="margin:0;"><strong>Device:</strong> {esc_device}</p>
        </div>
        <p style="font-size:14px;color:#475569;">
          <strong>Office Address:</strong> {html.escape(settings.business_address)}<br/>
          <strong>Phone:</strong> {html.escape(settings.business_primary_phone)}, {html.escape(settings.business_secondary_phone)}
        </p>
      </div>
    </div>
    """

    owner_subject = f"New Service Booking [{booking.booking_reference}] - {service.name}"
    owner_plain = (
        f"New Service Booking Received\n\n"
        f"Booking Reference: {booking.booking_reference}\n"
        f"Service: {service.name}\n"
        f"Date: {slot_date_str}\n"
        f"Time Slot: {slot_window}\n"
        f"Mode: {booking.preferred_mode}\n\n"
        f"Customer Name: {booking.customer_name}\n"
        f"Phone: {booking.customer_phone}\n"
        f"Email: {booking.customer_email}\n"
        f"Address: {booking.customer_address}\n"
        f"Device Details: {booking.device_details or 'Not specified'}\n"
        f"Issue Description: {booking.issue_description}\n"
    )
    owner_html = f"""
    <div style="font-family:Segoe UI,Arial,sans-serif;max-width:600px;margin:0 auto;border:1px solid #e2e8f0;border-radius:10px;overflow:hidden;">
      <div style="background:#081A34;color:#ffffff;padding:18px 24px;">
        <h2 style="margin:0;font-size:18px;">New Appointment: {esc_ref}</h2>
      </div>
      <div style="padding:22px;background:#ffffff;color:#1e293b;">
        <table style="width:100%;border-collapse:collapse;font-size:14px;">
          <tr><td style="padding:6px 0;font-weight:600;">Service</td><td>{esc_service}</td></tr>
          <tr><td style="padding:6px 0;font-weight:600;">Date &amp; Slot</td><td>{html.escape(slot_date_str)} ({html.escape(slot_window)})</td></tr>
          <tr><td style="padding:6px 0;font-weight:600;">Mode</td><td>{esc_mode}</td></tr>
          <tr><td style="padding:6px 0;font-weight:600;">Customer</td><td>{esc_name}</td></tr>
          <tr><td style="padding:6px 0;font-weight:600;">Phone</td><td>{esc_phone}</td></tr>
          <tr><td style="padding:6px 0;font-weight:600;">Email</td><td>{esc_email}</td></tr>
          <tr><td style="padding:6px 0;font-weight:600;">Address</td><td>{esc_address}</td></tr>
          <tr><td style="padding:6px 0;font-weight:600;">Device</td><td>{esc_device}</td></tr>
          <tr><td style="padding:6px 0;font-weight:600;">Issue</td><td>{esc_issue}</td></tr>
        </table>
      </div>
    </div>
    """

    customer_sent = send_smtp_email(
        settings, booking.customer_email, customer_subject, customer_plain, customer_html
    )
    owner_sent = send_smtp_email(
        settings, settings.owner_notification_email, owner_subject, owner_plain, owner_html
    )
    return customer_sent, owner_sent


def send_enquiry_notification(settings: Settings, enquiry: ProductEnquiry) -> bool:
    subject = f"New Product Enquiry: {enquiry.product_name} ({enquiry.customer_name})"
    plain = (
        f"New Product Enquiry\n\n"
        f"Product: {enquiry.product_name}\n"
        f"Category: {enquiry.category}\n"
        f"Quantity: {enquiry.quantity}\n"
        f"Customer: {enquiry.customer_name}\n"
        f"Phone: {enquiry.customer_phone}\n"
        f"Email: {enquiry.customer_email or 'Not provided'}\n"
        f"Message: {enquiry.message}\n"
    )
    html_body = (
        f"<h3>New Product Enquiry</h3>"
        f"<p><strong>Product:</strong> {html.escape(enquiry.product_name)} ({html.escape(enquiry.category)})</p>"
        f"<p><strong>Quantity:</strong> {enquiry.quantity}</p>"
        f"<p><strong>Customer:</strong> {html.escape(enquiry.customer_name)} | "
        f"<strong>Phone:</strong> {html.escape(enquiry.customer_phone)}</p>"
        f"<p><strong>Email:</strong> {html.escape(enquiry.customer_email or 'Not provided')}</p>"
        f"<p><strong>Message:</strong> {html.escape(enquiry.message)}</p>"
    )
    return send_smtp_email(settings, settings.owner_notification_email, subject, plain, html_body)


def send_contact_notification(settings: Settings, contact: ContactSubmission) -> bool:
    subject = f"Contact Enquiry: {contact.subject} ({contact.customer_name})"
    plain = (
        f"New Contact Submission\n\n"
        f"Customer: {contact.customer_name}\n"
        f"Phone: {contact.customer_phone}\n"
        f"Email: {contact.customer_email or 'Not provided'}\n"
        f"Subject: {contact.subject}\n"
        f"Message: {contact.message}\n"
    )
    html_body = (
        f"<h3>New Contact Message</h3>"
        f"<p><strong>From:</strong> {html.escape(contact.customer_name)} | "
        f"<strong>Phone:</strong> {html.escape(contact.customer_phone)}</p>"
        f"<p><strong>Email:</strong> {html.escape(contact.customer_email or 'Not provided')}</p>"
        f"<p><strong>Subject:</strong> {html.escape(contact.subject)}</p>"
        f"<p><strong>Message:</strong> {html.escape(contact.message)}</p>"
    )
    return send_smtp_email(settings, settings.owner_notification_email, subject, plain, html_body)
