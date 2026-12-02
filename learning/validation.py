from django.core.exceptions import ValidationError


def normalize(value):
    return ' '.join(value.strip().casefold().split())


def validate_exercise(kind, options, answer):
    if not isinstance(options, list) or any(not isinstance(option, str) for option in options):
        raise ValidationError('Варіанти мають бути списком текстових значень.')
    if len(options) > 12 or any(not option.strip() or len(option) > 100 for option in options):
        raise ValidationError('До 12 непорожніх варіантів, до 100 символів кожен.')
    if kind == 'choice':
        unique = {normalize(option) for option in options}
        if len(options) < 2 or len(unique) != len(options):
            raise ValidationError('Додайте щонайменше два різні варіанти без повторів.')
        if answer.strip() not in options:
            raise ValidationError({'answer': 'Правильна відповідь має бути серед варіантів.'})
    if kind == 'sequence':
        parts = [part.strip() for part in answer.split(',')]
        if len(parts) < 2 or not all(parts):
            raise ValidationError({'answer': 'Додайте щонайменше два непорожні кроки через кому.'})
