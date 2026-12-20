package tech.endorsed.signport.mixin.neoforge;

import com.llamalad7.mixinextras.injector.ModifyReturnValue;
import com.llamalad7.mixinextras.sugar.Local;
import net.minecraft.commands.CommandSourceStack;
import net.minecraft.commands.ParseContext;
import net.minecraft.server.level.ServerPlayer;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.injection.At;
import tech.endorsed.signport.neoforge.permission.NeoForgeCommandRequirement;

@Mixin(ParseContext.class)
interface ParseContextMixin {
    @ModifyReturnValue(method = "of(Lnet/minecraft/commands/CommandSourceStack;)Lnet/minecraft/commands/ParseContext;", at = @At("RETURN"))
    private static ParseContext signport$keepCommandSource(ParseContext context, @Local(argsOnly = true) CommandSourceStack source) {
        return new NeoForgeCommandRequirement.Context(context, source);
    }

    @ModifyReturnValue(method = "of(Lnet/minecraft/server/level/ServerPlayer;)Lnet/minecraft/commands/ParseContext;", at = @At("RETURN"))
    private static ParseContext signport$keepPlayerSource(ParseContext context, @Local(argsOnly = true) ServerPlayer player) {
        return new NeoForgeCommandRequirement.Context(context, player.createCommandSourceStack());
    }
}
