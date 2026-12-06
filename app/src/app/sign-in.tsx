import { useState } from 'react';
import { KeyboardAvoidingView, Platform, View } from 'react-native';

import { ApiError } from '@/lib/api';
import { useAuth } from '@/lib/auth';
import { Button, Field, Notice, Screen, Segmented, Text } from '@/ui/primitives';
import { space } from '@/ui/theme';

type Mode = 'sign-in' | 'register';

export default function SignIn() {
  const { signIn, register } = useAuth();
  const [mode, setMode] = useState<Mode>('sign-in');
  const [name, setName] = useState('');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function submit() {
    setBusy(true);
    setError(null);
    try {
      if (mode === 'sign-in') await signIn(email.trim(), password);
      else await register(name.trim(), email.trim(), password);
    } catch (e) {
      setError(e instanceof ApiError ? e.message : 'Could not sign in');
    } finally {
      setBusy(false);
    }
  }

  const canSubmit = email.includes('@') && password.length >= 8 && (mode === 'sign-in' || name.trim().length > 0);

  return (
    <KeyboardAvoidingView style={{ flex: 1 }} behavior={Platform.OS === 'ios' ? 'padding' : undefined}>
      <Screen>
        <View style={{ gap: space[2], paddingTop: space[12] }}>
          <Text variant="page">FinAI</Text>
          <Text tone="secondary">Your money from SMS, statements and voice, in one ledger.</Text>
        </View>
        <Segmented<Mode>
          value={mode}
          onChange={setMode}
          options={[
            { value: 'sign-in', label: 'Sign in' },
            { value: 'register', label: 'Create account' },
          ]}
        />
        <View style={{ gap: space[4] }}>
          {mode === 'register' ? <Field label="Name" value={name} onChangeText={setName} autoComplete="name" /> : null}
          <Field
            label="Email"
            value={email}
            onChangeText={setEmail}
            autoCapitalize="none"
            autoComplete="email"
            keyboardType="email-address"
            inputMode="email"
          />
          <Field
            label="Password"
            value={password}
            onChangeText={setPassword}
            secureTextEntry
            autoComplete={mode === 'sign-in' ? 'current-password' : 'new-password'}
            hint={mode === 'register' ? 'At least 8 characters' : undefined}
            onSubmitEditing={() => canSubmit && void submit()}
          />
          {error ? <Notice tone="negative">{error}</Notice> : null}
          <Button label={mode === 'sign-in' ? 'Sign in' : 'Create account'} onPress={submit} busy={busy} disabled={!canSubmit} />
        </View>
      </Screen>
    </KeyboardAvoidingView>
  );
}
