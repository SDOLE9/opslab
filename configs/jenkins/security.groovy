// Jenkins 首次启动自动初始化：创建 admin 用户（关闭匿名访问）
// 放在 $JENKINS_HOME/init.groovy.d/ 下，Jenkins 启动时自动执行；幂等（已配置则跳过）
import jenkins.model.*
import hudson.security.*

def instance = Jenkins.get()

if (!(instance.getSecurityRealm() instanceof HudsonPrivateSecurityRealm)) {
    def realm = new HudsonPrivateSecurityRealm(false)   // false = 关闭自助注册
    realm.createAccount("admin", "【改成你自己的密码】")  # 脱敏：原为实验环境密码
    instance.setSecurityRealm(realm)
    println "[init.groovy] 已创建 admin 用户"
}

def strategy = new FullControlOnceLoggedInAuthorizationStrategy()
strategy.setAllowAnonymousRead(false)
instance.setAuthorizationStrategy(strategy)
instance.save()
println "[init.groovy] 安全配置完成（登录后才可操作）"
