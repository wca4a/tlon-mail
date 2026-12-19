import { useIsFocused, useNavigation } from '@react-navigation/native';
import { useCallback } from 'react';
import { Pressable, Text, View } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';

import { useCurrentUserId } from '../../hooks/useCurrentUser';
import { useFeatureFlag } from '../../lib/featureFlags';
import { PlanetMailView } from './PlanetMailView';

// The lab link is entered locally and is never part of the navigation state.
// Leaving this screen or switching Tlon accounts drops the in-memory session.
export function PlanetMailScreen() {
  const [enabled] = useFeatureFlag('planetMailLab');
  const navigation = useNavigation();
  const focused = useIsFocused();
  const user = useCurrentUserId();
  const back = useCallback(() => navigation.goBack(), [navigation]);
  if (!focused) return null;
  return (
    <SafeAreaView style={{ flex: 1, backgroundColor: '#fff' }}>
      {enabled ? (
        <PlanetMailView key={user} onBack={back} />
      ) : (
        <View style={{ padding: 24 }}>
          <Text>Enable Local planet mail in Experimental features.</Text>
          <Pressable
            accessibilityRole="button"
            onPress={back}
            style={{ paddingVertical: 12 }}
          >
            <Text>Back</Text>
          </Pressable>
        </View>
      )}
    </SafeAreaView>
  );
}
