from django.test import TestCase
from rest_framework.test import APITestCase, APIClient
from rest_framework import status
from django.contrib.auth import get_user_model
from .models import ContactState, Contact, Message

User = get_user_model()


class ContactAPITestCase(APITestCase):
    """Tests para el CRUD de Contactos (clientes/prospectos)"""

    def setUp(self):
        self.client = APIClient()
        self.user = User.objects.create_user(username='testuser', password='testpass123')
        self.client.force_authenticate(user=self.user)
        self.contact_state = ContactState.objects.create(id='active', name='Active')
        self.contact = Contact.objects.create(
            company_name='Test Company',
            first_name='John',
            last_name='Doe',
            email='john@example.com',
            phone='+1234567890',
            state=self.contact_state
        )

    def test_list_contacts(self):
        """Listar todos los contactos con paginación"""
        response = self.client.get('/contacts/list/')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data['results']), 1)

    def test_create_contact(self):
        """Crear un nuevo contacto con empresa, nombre y email"""
        data = {
            'company_name': 'New Company',
            'first_name': 'Jane',
            'last_name': 'Smith',
            'email': 'jane@example.com',
            'state': self.contact_state.id
        }
        response = self.client.post('/contacts/list/', data)
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(Contact.objects.count(), 2)

    def test_create_contact_same_phone_different_email(self):
        existing = Contact.objects.get()
        response = self.client.post('/contacts/list/', {
            'company_name': 'Otra Empresa',
            'first_name': 'Ana',
            'last_name': 'Lopez',
            'email': 'ana@otraempresa.com',
            'phone': existing.phone,
            'state': existing.state_id,
        })
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        self.assertNotEqual(response.data['id'], str(existing.id))
        self.assertEqual(response.data['email'], 'ana@otraempresa.com')

    def test_create_contact_same_email_returns_existing(self):
        existing = Contact.objects.get()
        response = self.client.post('/contacts/list/', {
            'company_name': 'Otra Empresa',
            'first_name': 'Ana',
            'last_name': 'Lopez',
            'email': existing.email.upper(),
            'phone': '+5411999988',
            'state': existing.state_id,
        })
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.assertEqual(response.data['id'], str(existing.id))

    def test_validate_invalid_email(self):
        """Validar que el email tenga formato correcto"""
        data = {
            'company_name': 'Test Company',
            'first_name': 'John',
            'last_name': 'Doe',
            'email': 'invalid-email',
            'state': self.contact_state.id
        }
        response = self.client.post('/contacts/list/', data)
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_validate_short_phone(self):
        """Si el email ya existe, se retorna el contacto existente (dedup por email) ignorando datos inválidos"""
        data = {
            'company_name': 'Test Company',
            'first_name': 'John',
            'last_name': 'Doe',
            'email': 'john@example.com',
            'phone': '123',
            'state': self.contact_state.id
        }
        response = self.client.post('/contacts/list/', data)
        # El email ya existe → retorna el contacto existente sin crear duplicado
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(Contact.objects.count(), 1)

    def test_validate_short_phone_new_email(self):
        """Validar que el teléfono tenga al menos 7 caracteres para contactos nuevos"""
        data = {
            'company_name': 'Test Company',
            'first_name': 'New',
            'last_name': 'Person',
            'email': 'newperson@example.com',
            'phone': '123',
            'state': self.contact_state.id
        }
        response = self.client.post('/contacts/list/', data)
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)


class MessageAPITestCase(APITestCase):
    """Tests para el CRUD de Mensajes de contacto (formulario web)"""

    def setUp(self):
        self.client = APIClient()
        self.user = User.objects.create_user(username='testuser', password='testpass123')
        self.client.force_authenticate(user=self.user)
        self.contact_state = ContactState.objects.create(id='active', name='Active')
        self.message = Message.objects.create(
            company_name='Test Company',
            first_name='John',
            last_name='Doe',
            email='john@example.com',
            phone='+541152777200',
            country='Argentina',
            message='This is a test message with enough characters to pass validation.',
            state=self.contact_state
        )

    def test_list_messages(self):
        """Listar todos los mensajes recibidos con paginación"""
        response = self.client.get('/contacts/messages/')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data['results']), 1)

    def test_create_message(self):
        """Crear un nuevo mensaje desde formulario de contacto"""
        data = {
            'company_name': 'New Company',
            'first_name': 'Jane',
            'last_name': 'Smith',
            'email': 'newcustomer@example.com',
            'phone': '+541152777200',
            'country': 'Argentina',
            'message': 'This is a new message with enough characters to pass validation.',
            'state': self.contact_state.id
        }
        response = self.client.post('/contacts/messages/', data)
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(Message.objects.count(), 2)
        self.assertEqual(response.data['phone'], '+541152777200')

    def test_create_message_requires_core_fields(self):
        """Nombre, apellido, teléfono, email y mensaje son obligatorios; empresa y país no."""
        data = {
            'email': 'newcustomer@example.com',
            'message': 'This is a new message with enough characters to pass validation.',
            'state': self.contact_state.id
        }
        response = self.client.post('/contacts/messages/', data)
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('first_name', response.data)
        self.assertIn('last_name', response.data)
        self.assertIn('phone', response.data)
        self.assertNotIn('company_name', response.data)
        self.assertNotIn('country', response.data)

    def test_create_message_without_company_and_country(self):
        """Se puede crear un mensaje sin empresa ni país."""
        data = {
            'first_name': 'Jane',
            'last_name': 'Smith',
            'email': 'newcustomer@example.com',
            'phone': '+541152777200',
            'message': 'This is a new message with enough characters to pass validation.',
            'state': self.contact_state.id
        }
        response = self.client.post('/contacts/messages/', data)
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)

    def test_validate_short_message(self):
        """Validar que el mensaje tenga al menos 10 caracteres"""
        data = {
            'company_name': 'Test Company',
            'first_name': 'John',
            'last_name': 'Doe',
            'email': 'test@example.com',
            'phone': '+541152777200',
            'country': 'Argentina',
            'message': 'Short',
            'state': self.contact_state.id
        }
        response = self.client.post('/contacts/messages/', data)
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_validate_invalid_email_in_message(self):
        """Validar que el email tenga formato correcto en mensajes"""
        data = {
            'company_name': 'Test Company',
            'first_name': 'John',
            'last_name': 'Doe',
            'email': 'invalid-email',
            'phone': '+541152777200',
            'country': 'Argentina',
            'message': 'This is a valid message with enough characters.',
            'state': self.contact_state.id
        }
        response = self.client.post('/contacts/messages/', data)
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_validate_short_phone_in_message(self):
        """Validar que el teléfono tenga al menos 7 caracteres"""
        data = {
            'company_name': 'Test Company',
            'first_name': 'John',
            'last_name': 'Doe',
            'email': 'test@example.com',
            'phone': '123',
            'country': 'Argentina',
            'message': 'This is a valid message with enough characters.',
            'state': self.contact_state.id
        }
        response = self.client.post('/contacts/messages/', data)
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
