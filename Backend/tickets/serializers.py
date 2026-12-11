from rest_framework import serializers
from rest_framework.exceptions import PermissionDenied
from .models import ServiceTicket, TicketState, TicketPriority
from datetime import datetime
from django.utils import timezone
from .utils import (
    generate_secure_password,
    generate_username_from_contact,
    find_recent_duplicate_ticket,
)
from .emails import send_ticket_created_email
from .permissions import (
    user_can_view_ticket_priority,
    user_can_access_internal_notes,
)
from users.models import User, UserType, UserState
from attachments.models import Attachment
from attachments.serializers import AttachmentSerializer
from contacts.models import Contact, ContactState
from contacts.serializers import ContactSerializer
from contacts.signals import suppress_contact_created_emails
from products.models import Product
import logging

logger = logging.getLogger(__name__)


def _normalize_required_serial(value):
    """
    Ticket 9E: número de serie obligatorio en creación.
    Rechaza omitido/null/vacío/solo espacios; normaliza con strip.
    """
    if value is None:
        raise serializers.ValidationError(
            'numero_de_serie is required and cannot be blank'
        )
    if not isinstance(value, str):
        value = str(value)
    normalized = value.strip()
    if not normalized:
        raise serializers.ValidationError(
            'numero_de_serie is required and cannot be blank'
        )
    return normalized


class AssignedUserSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = ['id', 'username', 'first_name', 'last_name', 'email']
        read_only_fields = fields

class TicketStateSerializer(serializers.ModelSerializer):
    class Meta:
        model = TicketState
        fields = '__all__'

class TicketPrioritySerializer(serializers.ModelSerializer):
    class Meta:
        model = TicketPriority
        fields = '__all__'

class ServiceTicketSerializer(serializers.ModelSerializer):
    # Lista de todos los attachments asociados al ticket (read-only)
    attachments = serializers.SerializerMethodField(read_only=True)

    # Attachment principal como objeto con URL (read-only, se setea internamente)
    attachment = AttachmentSerializer(read_only=True)

    # Contact como objeto en las respuestas (GET), pero acepta ID en las escrituras (POST/PUT/PATCH)
    contact = ContactSerializer(read_only=True)
    contact_id = serializers.PrimaryKeyRelatedField(
        queryset=Contact.objects.all(),
        source='contact',
        write_only=True
    )

    # assigned_user como objeto en las respuestas, acepta ID en escrituras
    assigned_user = AssignedUserSerializer(read_only=True)
    assigned_user_id = serializers.PrimaryKeyRelatedField(
        queryset=User.objects.all(),
        source='assigned_user',
        write_only=True,
        required=False,
        allow_null=True
    )

    # producto_laqq con default=True para compatibilidad con tests existentes
    producto_laqq = serializers.BooleanField(required=False, default=True)

    class Meta:
        model = ServiceTicket
        fields = '__all__'
        read_only_fields = [
            'ticket_number',
            'assigned_at',
            'started_at',
            'diagnosed_at',
            'resolved_at',
            'quoted_at',
            'closed_at',
            'attachments',
        ]

    def get_attachments(self, obj):
        """
        Retorna todos los attachments asociados al ticket.
        Busca por attachable_type='ServiceTicket' y attachable_id=ticket.id
        """
        qs = Attachment.objects.filter(
            attachable_type='ServiceTicket',
            attachable_id=obj.id
        ).order_by('-created_at')
        return AttachmentSerializer(qs, many=True, context=self.context).data

    def to_representation(self, instance):
        data = super().to_representation(instance)
        request = self.context.get('request')
        user = getattr(request, 'user', None) if request else None
        # Urgencia retirada de ST: no exponer priority en API operativa.
        data.pop('priority', None)
        if not user_can_access_internal_notes(user):
            data.pop('internal_notes', None)
        return data

    def validate_description(self, value):
        if not value or not value.strip():
            raise serializers.ValidationError("Description is required")
        return value

    def validate(self, data):
        """Validaciones cruzadas de campos"""
        request = self.context.get('request')
        user = getattr(request, 'user', None) if request else None

        # Envío explícito de internal_notes por no autorizado → 403 (no silent drop).
        initial = getattr(self, 'initial_data', None) or {}
        if 'internal_notes' in initial and not user_can_access_internal_notes(user):
            raise PermissionDenied(
                'No tiene permiso para modificar internal_notes.'
            )

        if self.instance:
            producto_laqq = data.get('producto_laqq', self.instance.producto_laqq)
            # PUT/PATCH: el estado solo cambia por acciones de workflow.
            data.pop('state', None)
            # Urgencia retirada: no modificar priority vía PUT/PATCH.
            data.pop('priority', None)
        else:
            producto_laqq = data.get('producto_laqq')
            if producto_laqq is None:
                producto_laqq = True

            # Ticket 9E: serie obligatoria solo en creación (no invalidar históricos).
            if 'numero_de_serie' not in self.initial_data:
                raise serializers.ValidationError({
                    'numero_de_serie': 'numero_de_serie is required and cannot be blank'
                })
            data['numero_de_serie'] = _normalize_required_serial(
                self.initial_data.get('numero_de_serie')
            )

        if producto_laqq is False:
            if not data.get('marca') and (not self.instance or not self.instance.marca):
                raise serializers.ValidationError({'marca': 'Marca is required when producto_laqq is False'})
            if not data.get('modelo') and (not self.instance or not self.instance.modelo):
                raise serializers.ValidationError({'modelo': 'Modelo is required when producto_laqq is False'})
        else:
            if 'product' in data and data['product']:
                data['product_name'] = data['product'].name

        return data

    def create(self, validated_data):
        """
        Crear ticket con número automático, estado inicial received,
        usuario cliente automático y envío de email con credenciales.
        Soft-dedup: mismo contacto + serie + descripción en ventana corta
        reutiliza el ticket existente sin reenviar email.
        """
        if isinstance(validated_data.get('description'), str):
            validated_data['description'] = validated_data['description'].strip()
        if isinstance(validated_data.get('numero_de_serie'), str):
            validated_data['numero_de_serie'] = validated_data['numero_de_serie'].strip()

        contact = validated_data.get('contact')
        duplicate = find_recent_duplicate_ticket(
            contact=contact,
            numero_de_serie=validated_data.get('numero_de_serie', ''),
            description=validated_data.get('description', ''),
        )
        if duplicate:
            self._dedup_replay = True
            logger.info(
                f"Duplicate ticket create suppressed; reusing {duplicate.ticket_number}"
            )
            return duplicate

        self._dedup_replay = False

        if not validated_data.get('ticket_number'):
            year = datetime.now().year
            last_ticket = ServiceTicket.objects.filter(
                ticket_number__startswith=f'T-{year}'
            ).order_by('-created_at').first()

            if last_ticket and last_ticket.ticket_number:
                try:
                    last_number = int(last_ticket.ticket_number.split('-')[-1])
                    new_number = last_number + 1
                except (ValueError, IndexError):
                    new_number = 1
            else:
                new_number = 1

            validated_data['ticket_number'] = f'T-{year}-{new_number:05d}'

        # Estado inicial operativo: received (T9)
        try:
            validated_data['state'] = TicketState.objects.get(id='received')
        except TicketState.DoesNotExist:
            pass

        # Urgencia retirada: siempre medium en creación
        validated_data.pop('priority', None)
        try:
            validated_data['priority'] = TicketPriority.objects.get(id='medium')
        except TicketPriority.DoesNotExist:
            pass

        ticket = super().create(validated_data)

        # Crear usuario cliente automáticamente si no existe
        contact = ticket.contact
        username = None
        password = None

        try:
            # Verificar si el contacto ya tiene un usuario asociado
            existing_user = User.objects.filter(email=contact.email).first()

            if not existing_user:
                # Generar credenciales
                username = generate_username_from_contact(contact)
                password = generate_secure_password()

                # Obtener user_type 'client' y user_state 'active'
                client_type = UserType.objects.get(id='client')
                active_state = UserState.objects.get(id='active')

                # Crear nuevo usuario
                user = User.objects.create_user(
                    username=username,
                    email=contact.email,
                    password=password,
                    first_name=contact.first_name,
                    last_name=contact.last_name,
                    user_type=client_type,
                    state=active_state,
                )

                logger.info(f"Client user created: {username} for ticket {ticket.ticket_number}")
            else:
                logger.info(f"Client user already exists: {existing_user.username} for ticket {ticket.ticket_number}")

        except Exception as e:
            logger.error(f"Error creating client user for ticket {ticket.ticket_number}: {str(e)}")
            # No fallar la creación del ticket si falla la creación del usuario

        # Notificación de creación: exactamente 1 mail a soporte + 1 al cliente
        try:
            send_ticket_created_email(ticket)
            logger.info(f"Ticket creation email sent for {ticket.ticket_number}")
        except Exception as e:
            logger.error(f"Error sending ticket email for {ticket.ticket_number}: {str(e)}")
            # No fallar la creación del ticket si falla el envío de email

        return ticket

    def update(self, instance, validated_data):
        """
        Actualizar campos no-estado. assigned_at se setea en model.save().
        El estado NUNCA se cambia aquí (congelado en validate).
        """
        validated_data.pop('state', None)
        validated_data.pop('priority', None)
        old_assigned_user = instance.assigned_user
        new_assigned_user = validated_data.get('assigned_user', old_assigned_user)
        if new_assigned_user and not old_assigned_user and not instance.assigned_at:
            validated_data['assigned_at'] = timezone.now()
        return super().update(instance, validated_data)


class ServiceTicketClientSerializer(ServiceTicketSerializer):
    """
    Lectura para clientes/anónimos: sin priority ni internal_notes.
    (to_representation del padre ya los elimina según permisos.)
    """


def get_service_ticket_serializer_class(request):
    """Serializer único; campos sensibles se filtran en to_representation."""
    return ServiceTicketSerializer


class TicketPackageSerializer(serializers.Serializer):
    """
    Serializer para crear un ticket de servicio completo con datos de contacto inline.

    Permite la creación pública de tickets sin necesidad de tener un contact_id previo.
    Busca o crea el contacto por email, luego crea el ticket.

    CAMPOS OBLIGATORIOS:
    - contact.email: Email del contacto
    - contact.first_name: Nombre del contacto
    - contact.last_name: Apellido del contacto
    - ticket.description: Descripción del problema (mínimo 20 caracteres)
    - ticket.numero_de_serie: Número de serie del producto

    CAMPOS OPCIONALES:
    - contact.company_name: Nombre de la empresa
    - contact.phone: Teléfono del contacto
    - contact.country: País del contacto
    - ticket.producto_laqq: Boolean (default: true) - True si es producto Laqq, False si es externo
    - ticket.product: UUID del producto (si producto_laqq=true)
    - ticket.marca: Marca del producto (OBLIGATORIO si producto_laqq=false)
    - ticket.modelo: Modelo del producto (OBLIGATORIO si producto_laqq=false)
    - ticket.priority: ID de la prioridad (default: "medium")

    EJEMPLO DE PAYLOAD MÍNIMO (Producto Laqq):
    {
        "contact": {
            "email": "cliente@example.com",
            "first_name": "Juan",
            "last_name": "Pérez"
        },
        "ticket": {
            "description": "El equipo no enciende correctamente desde ayer",
            "producto_laqq": true,
            "numero_de_serie": "ABC123456"
        }
    }

    EJEMPLO DE PAYLOAD (Producto Externo):
    {
        "contact": {
            "email": "cliente@example.com",
            "first_name": "Juan",
            "last_name": "Pérez"
        },
        "ticket": {
            "description": "El equipo presenta fallas en el motor",
            "producto_laqq": false,
            "marca": "Bosch",
            "modelo": "XTR-500",
            "numero_de_serie": "XYZ789"
        }
    }
    """
    contact = serializers.DictField()
    ticket = serializers.DictField()

    def validate_contact(self, value):
        """Validar datos del contacto"""
        required_fields = ['email', 'first_name', 'last_name']
        for field in required_fields:
            if field not in value or not value[field]:
                raise serializers.ValidationError(
                    f"Field '{field}' is required in contact data"
                )

        import re
        email_regex = r'^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$'
        if not re.match(email_regex, value['email']):
            raise serializers.ValidationError("Invalid email format")

        return value

    def validate_ticket(self, value):
        """Validar datos del ticket"""
        if 'description' not in value or not value['description'] or not value['description'].strip():
            raise serializers.ValidationError(
                "Field 'description' is required in ticket data"
            )

        # Ticket 9E: número de serie obligatorio en creación pública/package
        if 'numero_de_serie' not in value:
            raise serializers.ValidationError(
                "Field 'numero_de_serie' is required in ticket data"
            )
        value['numero_de_serie'] = _normalize_required_serial(value.get('numero_de_serie'))

        # Obtener producto_laqq (default: True)
        producto_laqq = value.get('producto_laqq', True)

        # Validación condicional según producto_laqq
        if not producto_laqq:
            # Producto externo: marca y modelo son obligatorios
            if not value.get('marca'):
                raise serializers.ValidationError("Field 'marca' is required when producto_laqq is False")
            if not value.get('modelo'):
                raise serializers.ValidationError("Field 'modelo' is required when producto_laqq is False")
        else:
            # Producto Laqq: validar product si está presente
            if 'product' in value and value['product']:
                if not Product.objects.filter(id=value['product']).exists():
                    raise serializers.ValidationError(
                        f"Product with id '{value['product']}' does not exist"
                    )

        # Validar priority solo si el usuario interno puede fijarla
        request = self.context.get('request')
        user = getattr(request, 'user', None) if request else None
        if user_can_view_ticket_priority(user):
            if 'priority' in value and value['priority']:
                if not TicketPriority.objects.filter(id=value['priority']).exists():
                    raise serializers.ValidationError(
                        f"TicketPriority with id '{value['priority']}' does not exist"
                    )

        # Envío explícito de internal_notes por no autorizado → 403
        if 'internal_notes' in value and not user_can_access_internal_notes(user):
            raise PermissionDenied(
                'No tiene permiso para modificar internal_notes.'
            )

        return value

    def create(self, validated_data):
        """
        Buscar o crear contacto, y crear el ticket con estado 'new' por defecto.
        También crea automáticamente un usuario cliente y envía email con credenciales.
        """
        contact_data = validated_data['contact']
        ticket_data = validated_data['ticket']

        # 1. Buscar o crear contacto por email
        email = contact_data['email']
        contact = Contact.objects.filter(email=email).first()

        if not contact:
            default_state = ContactState.objects.filter(id='new').first()
            if not default_state:
                default_state = ContactState.objects.first()
            if not default_state:
                raise serializers.ValidationError(
                    "No ContactState available. Please create at least one ContactState."
                )

            # Suppress Contact module emails (BUSINESS_EMAIL + welcome) for this
            # create only; ticket emails are sent later via send_ticket_created_email.
            token = suppress_contact_created_emails.set(True)
            try:
                contact = Contact.objects.create(
                    email=email,
                    first_name=contact_data['first_name'],
                    last_name=contact_data['last_name'],
                    company_name=contact_data.get('company_name', ''),
                    phone=contact_data.get('phone', ''),
                    country=contact_data.get('country', ''),
                    state=default_state,
                )
            finally:
                suppress_contact_created_emails.reset(token)
            logger.info(f"New contact created with email {email}: {contact.id}")
        else:
            # Ticket 9D: contacto existente se reutiliza sin mutar company_name
            # ni otros campos (evita sobrescribir datos de BackOffice/otros módulos).
            logger.info(f"Contact found with email {email}: {contact.id}")

        description = (ticket_data['description'] or '').strip()
        numero_de_serie = ticket_data['numero_de_serie']  # ya normalizado en validate_ticket

        duplicate = find_recent_duplicate_ticket(
            contact=contact,
            numero_de_serie=numero_de_serie,
            description=description,
        )
        if duplicate:
            self._dedup_replay = True
            logger.info(
                f"Duplicate from-package suppressed; reusing {duplicate.ticket_number}"
            )
            return {
                'contact': contact,
                'ticket': duplicate,
            }

        self._dedup_replay = False

        # 2. Preparar datos del ticket
        ticket_create_data = {
            'contact': contact,
            'description': description,
            'numero_de_serie': numero_de_serie,
            'producto_laqq': ticket_data.get('producto_laqq', True),
            'marca': ticket_data.get('marca', ''),
            'modelo': ticket_data.get('modelo', ''),
        }

        # Producto (opcional, solo relevante si producto_laqq=True)
        if ticket_data.get('producto_laqq', True):
            if 'product' in ticket_data and ticket_data['product']:
                product = Product.objects.get(id=ticket_data['product'])
                ticket_create_data['product'] = product
                ticket_create_data['product_name'] = product.name
            else:
                ticket_create_data['product_name'] = ticket_data.get('product_name', '')
        else:
            # Producto externo: usar marca y modelo
            ticket_create_data['product_name'] = f"{ticket_data.get('marca', '')} {ticket_data.get('modelo', '')}".strip()

        # Urgencia retirada de ST: siempre medium
        try:
            ticket_create_data['priority'] = TicketPriority.objects.get(id='medium')
        except TicketPriority.DoesNotExist:
            default_priority = TicketPriority.objects.first()
            if default_priority:
                ticket_create_data['priority'] = default_priority

        # Estado inicial operativo: received (T9)
        try:
            ticket_create_data['state'] = TicketState.objects.get(id='received')
        except TicketState.DoesNotExist:
            pass

        # 3. Crear el ticket (auto-genera ticket_number en save())
        ticket = ServiceTicket.objects.create(**ticket_create_data)
        logger.info(f"Ticket created: {ticket.ticket_number}")

        # 4. Crear usuario cliente automáticamente si no existe
        username = None
        password = None
        try:
            existing_user = User.objects.filter(email=contact.email).first()
            if not existing_user:
                username = generate_username_from_contact(contact)
                password = generate_secure_password()
                client_type = UserType.objects.get(id='client')
                active_state = UserState.objects.get(id='active')
                User.objects.create_user(
                    username=username,
                    email=contact.email,
                    password=password,
                    first_name=contact.first_name,
                    last_name=contact.last_name,
                    user_type=client_type,
                    state=active_state,
                )
                logger.info(f"Client user created: {username} for ticket {ticket.ticket_number}")
        except Exception as e:
            logger.error(f"Error creating client user for ticket {ticket.ticket_number}: {str(e)}")

        # 5. Notificación de creación: exactamente 1 mail a soporte + 1 al cliente
        try:
            send_ticket_created_email(ticket)
            logger.info(f"Ticket creation email sent for {ticket.ticket_number}")
        except Exception as e:
            logger.error(f"Error sending ticket email for {ticket.ticket_number}: {str(e)}")

        return {
            'contact': contact,
            'ticket': ticket,
        }

    def to_representation(self, instance):
        context = {'request': self.context.get('request')}
        ticket_serializer_class = get_service_ticket_serializer_class(
            self.context.get('request')
        )
        return {
            'contact': ContactSerializer(instance['contact'], context=context).data,
            'ticket': ticket_serializer_class(instance['ticket'], context=context).data,
        }
