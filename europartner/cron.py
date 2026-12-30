from django.core.management import call_command

def checking_controllers():
    call_command('check_controllers')

def cleanup_old_injections():
    call_command('cleanup_injections')

def cleanup_old_cycles():
    call_command('cleanup_cycles')
